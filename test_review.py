"""Stage 11.7: developer review packet, evidence, feedback, accessible page and guarded fixes."""
import contextlib
import hashlib
import io
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from datetime import date
from html.parser import HTMLParser
from pathlib import Path
from unittest import mock

import remediation
import review

ROOT = Path(__file__).resolve().parent
CATALOG = json.loads((ROOT / "examples/services.json").read_bytes())


def git(repo, *args):
    return subprocess.run(["git", "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                           "-c", "commit.gpgsign=false", *args], cwd=repo, capture_output=True, check=True,
                          text=True, encoding="utf-8", errors="replace").stdout


def tree_digest(folder):
    return {p.relative_to(folder).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(Path(folder).rglob("*")) if p.is_file()}


class CurrencyChainTest(unittest.TestCase):
    def test_currency_removal_reaches_the_impact_chain_with_owners_and_evidence(self):
        # A private repository: the test must not depend on the project folder being a Git clone.
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp, "repo")
            for name in ("published.json", "proposed.json", "architecture.json", "services.json"):
                (repo / "examples").mkdir(parents=True, exist_ok=True)
                shutil.copy(ROOT / "examples" / name, repo / "examples" / name)
            for folder in ("consumers", "producers"):
                shutil.copytree(ROOT / "examples" / folder, repo / "examples" / folder)
            git(repo, "init", "-b", "main")
            git(repo, "add", "-A")
            git(repo, "commit", "-m", "fixture")
            output = Path(tmp, "report.json")
            result = subprocess.run([sys.executable, str(ROOT / "archguard.py"), "examples/published.json",
                                     "examples/proposed.json", "--consumers", "examples/consumers",
                                     "--producers", "examples/producers", "--architecture", "examples/architecture.json",
                                     "--catalog", "examples/services.json", "--json-out", str(output)],
                                    cwd=repo, capture_output=True, text=True, encoding="utf-8", check=False)
            if not output.exists() and "Go analizi" in result.stderr:
                self.skipTest("Go araç zinciri gerekli: " + result.stderr.strip()[:120])
            report = json.loads(output.read_text(encoding="utf-8"))
            packet = review.build(report, repo=repo, catalog=CATALOG)
            finding = next(f for f in packet["findings"] if f["type"] == "contract")
            self.assertEqual(finding["status"], "new")
            chain = {c["service"]: (c["degree"], c["path"], c["team"]) for c in finding["impact"]}
            self.assertEqual(chain["billing"], (1, ["payments", "billing"], "Billing"))
            self.assertEqual(chain["notifications"],
                             (4, ["payments", "billing", "invoice", "ledger", "notifications"], "Communications"))
            consumer = next(e for e in finding["evidence"] if e["role"] == "tüketici")
            self.assertEqual((consumer["file"], consumer["state"]), ("examples/consumers/billing/invoice-handler.ts", "ok"))
            self.assertIn("currency", consumer["excerpt"])
            self.assertEqual(len(consumer["commit"]), 40)
            self.assertEqual(finding["ruleVersion"]["digest"], report["decision"]["sha256"])
            summary = packet["summary"]
            self.assertEqual(summary["affectedServices"], sorted(chain))
            self.assertEqual(summary["highestRisk"], "P1")
            self.assertEqual(summary["order"][0], finding["id"])
            self.assertIn(finding["id"], review.markdown(packet))


class PullRequestReviewTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.repo = Path(temp.name)
        git(self.repo, "init", "-b", "main")
        (self.repo / "contracts").mkdir()
        shutil.copy(ROOT / "examples/published.json", self.repo / "contracts/payment.json")
        self.write("py/payments/app.py", "import requests\n\n\ndef sync():\n    requests.get('https://billing.test/sync')\n")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-m", "base")
        git(self.repo, "checkout", "-b", "feature")
        self.write("py/notifications/app.py",
                   "import requests\n\n\ndef notify():\n    return requests.get('https://billing.test/invoice')\n")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-m", "head")
        self.head = git(self.repo, "rev-parse", "HEAD").strip()

    def write(self, name, text):
        path = self.repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def report(self):
        output = self.repo / "report.json"
        result = subprocess.run([sys.executable, str(ROOT / "archguard.py"), "pr", "--base", "main",
                                 "--python-root", "py", "--architecture", str(ROOT / "examples/policies/organization.json"),
                                 "--catalog", str(ROOT / "examples/services.json"), "--json-out", str(output)],
                                cwd=self.repo, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(result.returncode, 1, result.stderr + result.stdout)
        return json.loads(output.read_text(encoding="utf-8"))

    def test_new_violations_are_separated_from_existing_debt(self):
        packet = review.build(self.report(), repo=self.repo, catalog=CATALOG)
        statuses = {(f["title"].split(" · ")[0], f["rule"]): f["status"] for f in packet["findings"]}
        self.assertEqual(statuses[("payments → billing", "layer")], "existing")
        self.assertEqual(statuses[("notifications → billing", "forbidden")], "new")
        summary = packet["summary"]
        self.assertEqual((summary["newViolations"], summary["existingDebt"]), (1, 1))
        self.assertEqual(summary["affectedServices"], ["notifications"])
        self.assertEqual(summary["commit"], self.head)
        first = packet["findings"][0]
        self.assertEqual((first["status"], first["ruleId"]), ("new", "AG-FORBID-notifications-billing"))
        self.assertIn("rationale", first)
        self.assertEqual(first["ruleVersion"]["id"], "pilot-organization")
        evidence = first["evidence"][0]
        self.assertEqual((evidence["file"], evidence["line"], evidence["commit"]), ("py/notifications/app.py", 5, self.head))
        self.assertIn("billing.test", evidence["excerpt"])
        self.assertNotIn(str(self.repo), json.dumps(packet))

    def test_evidence_states_and_hidden_content(self):
        source = review.Source(self.repo)
        stale = source.evidence(dict(file="py/notifications/app.py", line=99), "çağıran")
        missing = source.evidence(dict(file="py/removed/app.py", line=1), "çağıran")
        outside = source.evidence(dict(file=str(ROOT / "review.py"), line=1), "çağıran")
        self.assertEqual([stale["state"], missing["state"], outside["state"]], ["stale", "missing", "hidden"])
        self.assertIn("eski bir sürüm", stale["note"])
        self.assertNotIn("excerpt", outside)
        self.assertEqual(outside["file"], "review.py")
        quiet = review.Source(self.repo, excerpts=False).evidence(dict(file="py/payments/app.py", line=5), "çağıran")
        self.assertEqual(quiet["state"], "ok")
        self.assertNotIn("excerpt", quiet)
        self.write("py/notifications/app.py", "# rewritten in the working tree\n")
        pinned = review.Source(self.repo, self.head).evidence(dict(file="py/notifications/app.py", line=5), "çağıran")
        self.assertIn("billing.test", pinned["excerpt"])

    def test_missing_baseline_is_a_visible_warning(self):
        report = self.report()
        report["architecture"].pop("introduced")
        packet = review.build(report, repo=self.repo)
        self.assertTrue(all(f["status"] == "unknown" for f in packet["findings"] if f["type"] == "architecture"))
        self.assertTrue(any("Temel sürümle karşılaştırma yok" in w for w in packet["summary"]["warnings"]))


class FeedbackTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.store = Path(self.tmp.name, "feedback.jsonl")
        self.patch = mock.patch.object(review, "today", lambda: date(2026, 12, 17))
        self.patch.start()
        self.addCleanup(self.patch.stop)

    def report(self):
        violation = {"rule": "layer", "ruleId": "AG-LAYER", "severity": "error", "consumer": "payments",
                     "provider": "billing", "kind": "http", "topic": "billing.test", "path": ["payments", "billing"],
                     "evidence": [{"caller": {"service": "payments", "file": "p.py", "line": 1}}]}
        return {"result": "FAILED", "findings": [], "architecture": {
            "introduced": [violation], "resolved": [], "existing": 0,
            "after": {"violations": [violation], "policy": {"id": "org", "digest": "sha256:" + "0" * 64}}}}

    def test_feedback_is_validated_recorded_and_never_changes_the_rule(self):
        for bad in (dict(verdict="maybe"), dict(reason=" "), dict(review_by="2027-12-31"), dict(review_by="2026-12-01")):
            args = dict(verdict="false-alarm", reason="Test ortamı çağrısı", reviewer="ayse", review_by="2027-01-31")
            args.update(bad)
            with self.subTest(bad), self.assertRaises(ValueError):
                review.add_feedback(self.store, "A-1", **args)
        before = review.build(self.report())
        finding = before["findings"][0]["id"]
        review.add_feedback(self.store, finding, "true-issue", "İlk bakış", "burak", "2027-01-15")
        review.add_feedback(self.store, finding, "false-alarm", "Yalnız test ortamında çağrılıyor", "ayse", "2027-01-31")
        after = review.build(self.report(), feedback=review.load_feedback(self.store))
        item = after["findings"][0]
        self.assertEqual((item["feedback"]["verdict"], item["feedback"]["count"]), ("false-alarm", 2))
        for key in ("rule", "ruleId", "severity", "status", "ruleVersion"):
            self.assertEqual(item[key], before["findings"][0][key])
        owner, = after["summary"]["ruleOwnerInput"]
        self.assertEqual((owner["rule"], owner["count"]), ("AG-LAYER", 1))
        self.assertIn("kuralı değiştirmez", owner["note"])
        with mock.patch.object(review, "today", lambda: date(2027, 2, 1)):
            later = review.build(self.report(), feedback=review.load_feedback(self.store))
        self.assertTrue(later["findings"][0]["feedback"]["due"])
        self.assertTrue(any("Gözden geçirme tarihi gelen" in w for w in later["summary"]["warnings"]))

    def test_cli_feedback(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = review.main(["feedback", "add", "--store", str(self.store), "--finding", "A-1", "--verdict",
                                "expected-exception", "--reason", "Geçiş sürüyor", "--reviewer", "ayse",
                                "--review-by", "2027-02-01"])
        self.assertEqual(code, 0)
        self.assertIn("Beklenen istisna", out.getvalue())


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags, self.badges, self.buttons, self.text = [], [], [], []
        self._badge = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        self.tags.append((tag, attrs))
        if tag == "span" and "badge" in attrs.get("class", ""):
            self._badge = []
        if tag == "button":
            self.buttons.append(attrs)

    def handle_endtag(self, tag):
        if tag == "span" and self._badge is not None:
            self.badges.append("".join(self._badge).strip())
            self._badge = None

    def handle_data(self, data):
        self.text.append(data)
        if self._badge is not None:
            self._badge.append(data)


class AccessibilityTest(unittest.TestCase):
    def test_page_is_keyboard_small_screen_and_colour_independent(self):
        long_name = "payments-settlement-reconciliation-" * 4 + "service"
        violation = {"rule": "layer", "severity": "error", "consumer": long_name, "provider": "billing",
                     "kind": "http", "topic": "billing.test", "path": [long_name, "billing"],
                     "evidence": [{"caller": {"service": long_name, "file": "x.py", "line": 1}}]}
        old = dict(violation, consumer="ledger", path=["ledger", "billing"])
        report = {"result": "FAILED", "findings": [], "architecture": {
            "introduced": [violation], "resolved": [], "existing": 1,
            "after": {"violations": [violation, old], "compliance": "partial",
                      "coverage": {"unresolved": 2, "unpublishedTopics": 0, "criticalGaps": []}}}}
        page_html = review.render_html(review.build(report))
        page = Page()
        page.feed(page_html)
        tags = dict((t, a) for t, a in page.tags)
        self.assertEqual(tags["html"].get("lang"), "tr")
        self.assertTrue(any(t == "meta" and a.get("name") == "viewport" for t, a in page.tags))
        self.assertTrue(any(t == "a" and a.get("href") == "#bulgular" for t, a in page.tags))
        self.assertTrue(page.buttons and all(b.get("type") == "button" and "aria-pressed" in b for b in page.buttons))
        self.assertIn("▲ YENİ", page.badges)
        self.assertIn("● MEVCUT BORÇ", page.badges)
        self.assertTrue(any(t == "summary" for t, _ in page.tags))
        self.assertIn(long_name, "".join(page.text))
        for rule in ("overflow-wrap:anywhere", "@media (max-width:640px)", ":focus-visible", "aria-live"):
            self.assertIn(rule, page_html)
        warning_at = page_html.index("Eksik veri uyarıları")
        self.assertLess(warning_at, page_html.index('role="group"'))
        self.assertNotIn("<script src", page_html)
        self.assertNotIn("<img", page_html)


class GuardedFixTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.base = Path(folder.name)
        self.root = self.base / "services"
        shutil.copytree(ROOT / "examples/remediation", self.root)
        self.policy = self.base / "architecture.json"
        shutil.copyfile(ROOT / "examples/architecture.json", self.policy)
        self.out = self.base / "out"

    def command(self, script):
        path = self.base / "check.py"
        path.write_text(script, encoding="utf-8")
        return f'"{sys.executable}" -B "{path}"'

    def run_preview(self, command, approval=None):
        with contextlib.redirect_stdout(io.StringIO()):
            return remediation.run(self.root, self.policy, self.out, approval, command)

    def test_patch_keeps_passing_tests_and_working_tree_is_untouched(self):
        command = self.command(
            "import os, sys\nsys.path.insert(0, os.getcwd())\nfrom contracts.money import Money\n"
            "from reporting.summary import summary\nassert summary([Money(15, 'TRY'), Money(10, 'TRY')]) == '25 TRY'\n")
        before = tree_digest(self.root)
        self.assertEqual(self.run_preview(command), 1)
        self.assertEqual(tree_digest(self.root), before)
        data = json.loads((self.out / "remediation.json").read_bytes())["remediation"]
        candidate, = data["candidates"]
        self.assertEqual((candidate["tests"]["before"], candidate["tests"]["after"]), (0, 0))
        self.assertFalse(candidate["tests"]["baselineFailed"])

    def test_patch_that_breaks_tests_is_withdrawn_and_cannot_be_approved(self):
        plain = self.run_preview(None)
        self.assertEqual(plain, 1)
        approval = json.loads((self.out / "remediation.json").read_bytes())["remediation"]["candidates"][0]["approval"]
        command = self.command(
            "import pathlib, sys\ntext = pathlib.Path('invoice/totals.py').read_text()\n"
            "sys.exit(0 if 'reporting.models' in text else 3)\n")
        before = tree_digest(self.root)
        self.run_preview(command)
        data = json.loads((self.out / "remediation.json").read_bytes())["remediation"]
        self.assertEqual(data["candidates"], [])
        withdrawn = next(m for m in data["manual"] if "tests" in m)
        self.assertEqual((withdrawn["tests"]["before"], withdrawn["tests"]["after"]), (0, 3))
        self.assertIn("testlerini bozuyor", withdrawn["advice"])
        with self.assertRaisesRegex(ValueError, "Onay geçersiz"):
            self.run_preview(command, approval)
        self.assertEqual(tree_digest(self.root), before)


if __name__ == "__main__":
    unittest.main()
