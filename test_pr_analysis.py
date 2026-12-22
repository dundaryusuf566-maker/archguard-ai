import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from java_analysis import compiler
from pathlib import Path


ROOT = Path(__file__).resolve().parent


class PullRequestTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.repo = Path(temp.name)
        self.git("init", "-b", "main")
        self.contracts = self.repo / "contracts"
        self.contracts.mkdir()
        self.payment = self.contracts / "payment.json"
        shutil.copy(ROOT / "examples/published.json", self.payment)
        self.commit()
        self.git("checkout", "-b", "feature")

    def git(self, *args):
        subprocess.run(["git", "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                        "-c", "commit.gpgsign=false", *args],
                       cwd=self.repo, capture_output=True, check=True)

    def commit(self):
        self.git("add", "-A")
        self.git("commit", "-m", "fixture")

    def analyze(self, *options):
        # Roots may now be given more than once (Tur 6e); a test that names its own consumers replaces the default.
        default = [] if "--consumers" in options else ["--consumers", str(ROOT / "examples/consumers")]
        return subprocess.run([sys.executable, str(ROOT / "archguard.py"), "pr", "--base", "main",
                               *default, *options],
                              cwd=self.repo, capture_output=True, text=True, encoding="utf-8")

    def test_api_pr_uses_commits_and_still_counts_deleted_operations(self):
        from api_analysis import dependencies
        try:
            dependencies()
        except ValueError as exc:
            self.skipTest(str(exc))
        api = self.repo / "api"
        shutil.copytree(ROOT / "examples/api/published", api)
        self.commit()
        self.git("branch", "published")
        (api / "ledger/openapi.yaml").unlink()
        self.commit()
        (api / "notifications/ledger.py").write_text("invalid(", encoding="utf-8")
        output = self.repo / "report.json"
        result = self.analyze("--base", "published", "--consumers", "ts", "--api-root", "api",
                              "--architecture", str(ROOT / "examples/architecture.json"),
                              "--json-out", str(output))
        self.assertEqual(result.returncode, 1, result.stderr)
        report = json.loads(output.read_bytes())
        issue, = report["findings"]
        self.assertEqual(issue["consumers"][0]["file"], "api/notifications/ledger.py")
        self.assertEqual(issue["path"], "api/ledger/openapi.yaml")
        self.assertEqual(issue["impact"]["degree"], {"notifications": 1})
        self.assertEqual(report["architecture"]["introduced"], [])
        self.assertEqual(report["result"], "FAILED")
        # 12.2.3: the result names the policy that decided it
        self.assertEqual((report["policy"]["id"], report["policy"]["schema"]), ("architecture.json", "legacy"))
        self.assertRegex(report["policy"]["digest"], "^sha256:[0-9a-f]{64}$")

    def test_rust_pr_uses_committed_sources_and_workspace(self):
        from rust_analysis import parser
        try:
            parser()
        except ValueError as exc:
            self.skipTest(str(exc))
        root = self.repo / "rust"
        shutil.copytree(ROOT / "examples/six-language/rust", root)
        self.commit()
        (root / "Cargo.toml").write_text("[invalid", encoding="utf-8")
        (root / "audit/src/lib.rs").write_text("fn invalid(", encoding="utf-8")
        output = self.repo / "report.json"
        result = self.analyze("--consumers", "ts", "--rust-root", "rust",
                              "--architecture", str(ROOT / "examples/architecture.json"),
                              "--json-out", str(output))
        self.assertIn(result.returncode, (0, 1), result.stderr)
        report = json.loads(output.read_bytes())["architecture"]
        self.assertEqual(report["before"]["dependencies"], 0)
        after = report["after"]
        edge, = [e for e in after["edges"] if e["kind"] == "cargo"]
        self.assertEqual(edge["evidence"][0]["caller"]["file"], "rust/audit/Cargo.toml")
        self.assertEqual({e["path"] for e in after["endpoints"]}, {"/audit", "/archive/{id}"})

    def test_go_publisher_to_typescript_consumer(self):
        producers = self.repo / "producers"
        shutil.copytree(ROOT / "examples/producers", producers)
        decoy = producers / "payments" / "decoy.go"
        decoy.write_text('''package payments
import bus "example.com/archguard/pilot/events"
func unrelated() {
    bus.Publish("urn:archguard:RefundCompleted:v1", nil)
    bus := struct{ Publish func(string, map[string]string) }{}
    bus.Publish("urn:archguard:PaymentCompleted:v1", nil)
}
''', encoding="utf-8")
        shutil.copy(ROOT / "examples/proposed.json", self.payment)
        self.commit()
        report = self.repo / ".git" / "report.json"
        options = ["--producers", str(producers), "--json-out", str(report),
                   "--catalog", str(ROOT / "examples/services.json")]
        result = self.analyze(*options)
        self.assertEqual(result.returncode, 1, result.stderr)
        data = json.loads(report.read_text(encoding="utf-8"))
        self.assertEqual(data["result"], "FAILED")
        self.assertEqual([group["priority"] for group in data["review"]["teams"]], [100, 65, 35, 15])
        self.assertEqual(data["review"]["uncatalogued"], [])
        finding, = data["findings"]
        self.assertEqual(finding["field"], "currency")
        self.assertEqual(finding["repair"], {"field": "currency", "type": "string", "restore": True})
        self.assertEqual(finding["producers"][0]["line"], 6)
        self.assertEqual(finding["consumers"][0]["line"], 4)
        self.assertIn("publisher.go:6", result.stdout)
        self.assertIn("invoice-handler.ts:4", result.stdout)
        self.assertNotIn("decoy.go", result.stdout)
        shutil.copy(ROOT / "examples/published.json", self.payment)
        self.commit()
        result = self.analyze(*options)
        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads(report.read_text(encoding="utf-8"))
        self.assertEqual(data["result"], "PASSED")
        self.assertEqual(data["findings"], [])
        self.assertEqual(data["review"]["teams"], [])
        self.assertNotIn("publisher.go", result.stdout)

    def test_event_only_pr_uses_committed_graphs(self):
        for root in ("consumers", "producers"):
            shutil.copytree(ROOT / "examples" / root, self.repo / root)
        self.commit()
        self.git("branch", "baseline")
        change = self.repo / "consumers/notifications/feedback.ts"
        change.write_text('import { subscribe, publish } from "@archguard/events";\n'
                          'subscribe("urn:archguard:InvoiceIssued:v1", e => {});\n'
                          'publish("feedback", { currency: "TRY" });\n', encoding="utf-8")
        listener = self.repo / "consumers/billing/feedback.ts"
        listener.write_text('import { subscribe } from "@archguard/events";\n'
                            'subscribe("feedback", e => {});\n', encoding="utf-8")
        self.commit()
        change.write_text("invalid ! ! syntax", encoding="utf-8")
        output = self.repo / "architecture-report.json"
        result = self.analyze("--base", "baseline", "--consumers", "consumers",
                              "--producers", "producers", "--architecture",
                              str(ROOT / "examples/architecture.json"), "--json-out", str(output))
        self.assertEqual(result.returncode, 1, result.stderr)
        report = json.loads(output.read_bytes())
        self.assertEqual(report["findings"], [])
        self.assertEqual(report["result"], "FAILED")
        delta = report["architecture"]
        self.assertEqual(delta["before"]["score"], 100)
        self.assertEqual(delta["after"]["dependencies"], 7)
        self.assertEqual(delta["after"]["score"], 28.57)
        cycles = [v for v in delta["introduced"] if v["rule"] == "cycle"]
        self.assertEqual({(v["consumer"], v["provider"]) for v in cycles}, {
            ("billing", "notifications"), ("notifications", "billing"),
            ("notifications", "ledger"), ("ledger", "invoice"), ("invoice", "billing")})
        for violation in cycles:
            self.assertEqual(violation["path"][0], violation["path"][-1])
        self.assertEqual({v["rule"] for v in delta["introduced"]}, {"cycle", "layer", "forbidden"})
        self.assertNotIn(str(self.repo), str(delta))

    def test_python_uses_committed_ast_for_impact_and_pr_delta(self):
        shutil.copytree(ROOT / "examples/producers", self.repo / "go")
        shutil.copytree(ROOT / "examples/trilingual/ts", self.repo / "ts")
        shutil.copytree(ROOT / "examples/trilingual/python", self.repo / "py")
        source = self.repo / "py/invoice/consumer.py"
        original = source.read_text(encoding="utf-8")
        source.write_text(original.replace('requests.get("https://reporting.test/status")', 'pass'), encoding="utf-8")
        self.commit()
        self.git("branch", "baseline")
        source.write_text(original, encoding="utf-8")
        shutil.copy(ROOT / "examples/proposed.json", self.payment)
        self.commit()
        source.write_text("broken syntax !", encoding="utf-8")
        output = self.repo / "report.json"
        options = ["--base", "baseline", "--consumers", "ts", "--go-root", "go",
                   "--python-root", "py", "--json-out", str(output)]
        result = self.analyze(*options, "--architecture", str(ROOT / "examples/architecture.json"),
                              "--catalog", str(ROOT / "examples/services.json"))
        self.assertEqual(result.returncode, 1, result.stderr)
        data = json.loads(output.read_bytes())
        finding, = data["findings"]
        self.assertEqual(finding["consumers"][0]["file"], "py/invoice/consumer.py")
        self.assertEqual(finding["impact"]["degree"], {"invoice": 1, "ledger": 2, "reporting": 3})
        delta = data["architecture"]
        self.assertEqual((delta["before"]["score"], delta["after"]["score"]), (100, 40))
        self.assertEqual(len(delta["introduced"]), 4)
        self.assertEqual({e["kind"] for e in delta["after"]["edges"]}, {"event", "import", "http"})
        self.assertNotIn(str(self.repo), str(data))
        self.assertEqual(self.analyze(*options).returncode, 1)
        self.assertEqual(json.loads(output.read_bytes())["findings"][0]["consumers"], finding["consumers"])

    @unittest.skipUnless(compiler(), "JDK required for Java PR analysis")
    def test_java_pr_uses_committed_listener_and_relative_evidence(self):
        file = self.repo / "java/billing/src/App.java"
        file.parent.mkdir(parents=True)
        file.write_text("""import org.springframework.kafka.annotation.KafkaListener;
import org.springframework.web.bind.annotation.*;
@RestController class App {
    @KafkaListener(topics="urn:archguard:PaymentCompleted:v1")
    void receive(Payment event) { consume(event.getCurrency()); }
    @GetMapping("/ready") String ready() { return "yes"; }
}
""", encoding="utf-8")
        shutil.copy(ROOT / "examples/proposed.json", self.payment)
        self.commit()
        file.write_text("not valid java!", encoding="utf-8")
        output = self.repo / "report.json"
        result = self.analyze("--consumers", "ts", "--java-root", "java",
                              "--architecture", str(ROOT / "examples/architecture.json"),
                              "--json-out", str(output))
        self.assertEqual(result.returncode, 1, result.stderr)
        data = json.loads(output.read_bytes())
        hit, = data["findings"][0]["consumers"]
        self.assertEqual((hit["service"], hit["line"], hit["subscriptionLine"]), ("billing", 5, 4))
        self.assertEqual(hit["file"], "java/billing/src/App.java")
        self.assertEqual(data["architecture"]["after"]["endpoints"][0]["file"], hit["file"])
        self.assertEqual(data["architecture"]["before"]["endpoints"], [])

    def test_csharp_pr_uses_committed_sources_projects_and_topics(self):
        from csharp_analysis import parser
        try:
            parser()
        except ValueError as exc:
            self.skipTest(str(exc))
        root = self.repo / "dotnet"
        shutil.copytree(ROOT / "examples/five-language/csharp", root)
        topics = root / "archguard-topics.json"
        mapping = json.loads(topics.read_bytes())
        mapping["Pilot.Contracts.NotificationSent"] = "urn:archguard:PaymentCompleted:v1"
        topics.write_text(json.dumps(mapping), encoding="utf-8")
        shutil.copy(ROOT / "examples/proposed.json", self.payment)
        self.commit()
        topics.write_text("invalid", encoding="utf-8")
        (root / "billing/Billing.csproj").write_text("<broken", encoding="utf-8")
        (root / "billing/BillingController.cs").write_text("invalid !", encoding="utf-8")
        output = self.repo / "report.json"
        result = self.analyze("--consumers", "ts", "--csharp-root", "dotnet",
                              "--architecture", str(ROOT / "examples/architecture.json"),
                              "--json-out", str(output))
        self.assertEqual(result.returncode, 1, result.stderr)
        report = json.loads(output.read_bytes())
        hit, = report["findings"][0]["consumers"]
        self.assertEqual(hit["file"], "dotnet/billing/BillingController.cs")
        self.assertEqual(hit["field"], "currency")
        after = report["architecture"]["after"]
        edge, = [e for e in after["edges"] if e["kind"] == "project"]
        self.assertEqual(edge["evidence"][0]["caller"]["file"], "dotnet/billing/Billing.csproj")
        self.assertEqual(after["endpoints"][0]["path"], "/api/billing/status")
        self.assertNotIn(str(self.repo), str(report))

    def test_divergent_target_multiple_changes_and_dirty_worktree(self):
        self.git("checkout", "main")
        self.payment.unlink()
        self.commit()
        self.git("checkout", "feature")
        shutil.copy(ROOT / "examples/proposed.json", self.payment)
        schema = json.loads(self.payment.read_text(encoding="utf-8"))
        schema["$id"] = "urn:archguard:Other:v1"
        (self.contracts / "other.json").write_text(json.dumps(schema), encoding="utf-8")
        self.commit()
        shutil.copy(ROOT / "examples/published.json", self.payment)
        result = self.analyze()
        self.assertEqual(result.returncode, 1, result.stderr)
        for finding in ("contracts/payment.json", "invoice-handler.ts:4", "contracts/other.json"):
            self.assertIn(finding, result.stdout)
        self.assertNotIn("refund-handler", result.stdout)

    def test_rename_delete_and_invalid_input(self):
        moved = self.contracts / "payment v1.json"
        self.payment.rename(moved)
        self.commit()
        result = self.analyze()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(moved.name, result.stdout)
        moved.write_text("{", encoding="utf-8")
        self.commit()
        result = self.analyze()
        self.assertEqual(result.returncode, 2)
        self.assertIn(moved.name, result.stderr)
        moved.unlink()
        self.commit()
        self.assertEqual(self.analyze().returncode, 1)
