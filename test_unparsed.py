"""Known limitation K3: a file that cannot be parsed is skipped and reported, never fatal or silent."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import archguard
import erosion
from java_analysis import compiler

ROOT = Path(__file__).resolve().parent
TOPIC = "urn:acc:Ok:v1"
GOOD = {
    "python": ("svc/good.py", f"from archguard.events import publish\npublish('{TOPIC}', {{}})\n"),
    "typescript": ("svc/good.ts", f'import {{ publish }} from "@archguard/events";\npublish("{TOPIC}", {{}});\n'),
    "go": ("svc/good.go", f'package svc\n\nimport bus "example.com/archguard/pilot/events"\n\nfunc F() {{ bus.Publish("{TOPIC}", 1) }}\n'),
    "java": ("svc/src/Good.java", "import org.springframework.kafka.core.KafkaTemplate;\n"
             f"class Good {{ KafkaTemplate<String,String> k; void f() {{ k.send(\"{TOPIC}\", \"x\"); }} }}\n"),
    "csharp": ("svc/Good.cs", "using RabbitMQ.Client;\nclass Good(IChannel channel) { async Task F() { "
               "await channel.BasicPublishAsync(exchange: \"acc\", routingKey: \"ok\", body: new byte[0]); } }\n"),
    "rust": ("svc/src/lib.rs", "use rdkafka::producer::{FutureProducer, FutureRecord};\n"
             f"pub async fn f(p: &FutureProducer) {{ let _ = p.send(FutureRecord::to(\"{TOPIC}\").payload(\"x\"), std::time::Duration::from_secs(1)).await; }}\n"),
}
BAD = {"python": "svc/bad.py", "typescript": "svc/bad.ts", "go": "svc/bad.go", "java": "svc/src/Bad.java",
       "csharp": "svc/Bad.cs", "rust": "svc/src/bad.rs"}
BROKEN = {"python": "def f(:\n", "typescript": "const = ;\n", "go": "package svc\nfunc (\n",
          "java": "class Bad { void x( { }\n", "csharp": "class Bad { void x( { }\n", "rust": "fn x( {\n"}


def write(root, name, text):
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


class ScannerTest(unittest.TestCase):
    def scan(self, language, root):
        if language == "typescript":
            return archguard.scan_services(root, None)[0]
        if language == "go":
            return archguard.scan_services(None, root)[0]
        return archguard.scan_services(None, None, **{f"{language}_root": root})[0]

    def test_every_language_reports_the_broken_file_and_keeps_the_rest(self):
        for language in GOOD:
            with self.subTest(language), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                name, text = GOOD[language]
                write(root, name, text)
                write(root, BAD[language], BROKEN[language])
                if language == "rust":
                    write(root, "svc/Cargo.toml", '[package]\nname = "svc"\nversion = "0.1.0"\n')
                try:
                    scan = self.scan(language, root)
                except ValueError as error:
                    if "gerekli" in str(error) or "Go analizi" in str(error):
                        self.skipTest(f"{language}: {error}")
                    raise
                unparsed, = scan["unparsed"]
                self.assertEqual((Path(unparsed["file"]).name, unparsed["service"]), (Path(BAD[language]).name, "svc"))
                self.assertGreaterEqual(unparsed["line"], 1)
                self.assertTrue(scan["publications"], f"{language}: the parsable file must still be scanned")


class ReportTest(unittest.TestCase):
    def test_partial_coverage_and_failure_by_default(self):
        scan = {"publications": [], "subscriptions": [], "references": [],
                "unparsed": [dict(service="billing", file="billing/x.py", line=3, reason="SyntaxError")]}
        legacy = json.loads((ROOT / "examples/architecture.json").read_bytes())
        edge = {"subscriptions": [dict(service="billing", topic="t", file="b.ts", line=1)],
                "publications": [dict(service="payments", topic="t", file="p.ts", line=1)]}
        result = erosion.inspect([edge, scan], legacy)
        self.assertEqual((result["compliance"], result["coverage"]["unparsedFiles"]), ("partial", 1))
        self.assertIn("1 ayrıştırılamayan dosya", "\n".join(erosion.lines({"after": result})))

    def test_cli_fails_unless_allowed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp, "src")
            write(root, "billing/good.py", "import requests\nrequests.get('https://payments.test/x')\n")
            write(root, "billing/bad.py", "def f(:\n")
            out = Path(tmp, "report.json")
            command = [sys.executable, "archguard.py", "examples/published.json", "examples/published.json",
                       "--python-root", str(root), "--architecture", "examples/architecture.json",
                       "--json-out", str(out)]
            strict = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
            report = json.loads(out.read_text(encoding="utf-8"))
            loose = subprocess.run(command + ["--allow-unparsed"], cwd=ROOT, capture_output=True, text=True,
                                   encoding="utf-8")
        self.assertEqual(strict.returncode, 1, strict.stdout + strict.stderr)
        self.assertIn("Ayrıştırılamayan dosya", strict.stdout)
        self.assertIn("--allow-unparsed", strict.stdout)
        self.assertEqual(report["result"], "FAILED")
        self.assertEqual(Path(report["unparsed"][0]["file"]).name, "bad.py")
        self.assertEqual(report["architecture"]["after"]["compliance"], "partial")
        self.assertEqual(loose.returncode, 0, loose.stdout + loose.stderr)


class PullRequestPathsTest(unittest.TestCase):
    def test_pr_mode_reports_repository_relative_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            def git(*args):
                subprocess.run(["git", "-c", "user.name=T", "-c", "user.email=t@example.invalid",
                                "-c", "commit.gpgsign=false", *args], cwd=repo, capture_output=True, check=True)
            git("init", "-b", "main")
            write(repo, "contracts/payment.json", (ROOT / "examples/published.json").read_text(encoding="utf-8"))
            write(repo, "py/billing/app.py", "from archguard.events import publish\n\ndef f(t):\n    publish(t, {})\n")
            git("add", "-A"); git("commit", "-m", "base"); git("checkout", "-b", "feature")
            write(repo, "py/billing/broken.py", "def f(:\n")
            git("add", "-A"); git("commit", "-m", "head")
            out = repo / "report.json"
            subprocess.run([sys.executable, str(ROOT / "archguard.py"), "pr", "--base", "main", "--python-root", "py",
                            "--architecture", str(ROOT / "examples/architecture.json"), "--json-out", str(out),
                            "--allow-unparsed"], cwd=repo, capture_output=True, text=True, encoding="utf-8")
            report = json.loads(out.read_text(encoding="utf-8"))
        gaps = report["architecture"]["after"]["unresolvedReferences"]
        self.assertEqual([(g["file"], g["kind"]) for g in gaps], [("py/billing/app.py", "event")])
        self.assertEqual(report["unparsed"][0]["file"], "py/billing/broken.py")
        text = json.dumps(report)
        self.assertNotIn(tempfile.gettempdir(), text)


if __name__ == "__main__":
    unittest.main()
