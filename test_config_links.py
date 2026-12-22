"""Tur 1: links that only exist in deployment configuration (config_links.py)."""
import json
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

import config_links

ROOT = Path(__file__).resolve().parent


def write(base, name, text):
    path = base / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(textwrap.dedent(text).lstrip(), encoding="utf-8")
    return path


class ConfigLinkTests(unittest.TestCase):
    def setUp(self):
        if config_links.yaml_module() is None:
            self.skipTest("PyYAML yok: python tools/project.py api")
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()
        src, deploy = self.base / "src", self.base / "deploy"
        write(src, "frontend/main.go", '''
            package main
            import "os"
            func main() { mustMapEnv(&addr, "CART_SERVICE_ADDR"); _ = os.Getenv("PRICING_URL"); _ = os.Getenv("REDIS_ADDR"); _ = os.Getenv("LISTEN_ADDR"); _ = os.Getenv("AUDIT_ENDPOINT") }
            ''')
        write(src, "cart/app.py", 'import os\nCATALOG = os.getenv("CATALOG_HOST", "catalog")\nODD = os.environ.get("ODD_URL")\n')
        write(src, "catalog/server.js", "const db = process.env.MONGO_URL || 'mongodb://mongo:27017';\n")
        write(src, "ledger/balancereader/Main.java", "class Main {}\n")
        write(src, "pricing/Program.cs", '''
            var http = builder.Services.AddHttpClient<Pricing>(o => o.BaseAddress = new("https+http://ledger-api"));
            eventBus.AddSubscription<PriceChangedIntegrationEvent, Handler>();
            ''')
        write(src, "ledger/Events.cs", "public record PriceChangedIntegrationEvent(int Id) : IntegrationEvent;\nvar e = new PriceChangedIntegrationEvent(1);\n")
        write(src, "web/Dockerfile", "FROM nginx\nENV CART_HOST=cart \\\n    CATALOG_HOST=catalog\n")
        write(src, "web/index.js", "fetch(process.env.CART_HOST)\n")
        write(src, "web/nginx.conf.template", "proxy_pass http://${CATALOG_HOST}:8080/;\n")
        write(src, "manifests-only/deploy.yaml", "kind: Service\n")  # no code: not a service
        write(deploy, "k8s.yaml", '''
            apiVersion: v1
            kind: ConfigMap
            metadata: {name: env}
            data:
              PRICING_URL: "http://pricing:80"
              AUDIT_ENDPOINT: "audit.[PROJECT].internal"
            ---
            apiVersion: apps/v1
            kind: Deployment
            metadata: {name: frontend}
            spec:
              template:
                spec:
                  containers:
                  - name: server
                    env:
                    - {name: CART_SERVICE_ADDR, value: "cartsvc:7070"}
                    - {name: REDIS_ADDR, value: "redis-cart:6379"}
                    envFrom:
                    - configMapRef: {name: env}
            ---
            apiVersion: v1
            kind: Service
            metadata: {name: cartsvc}
            spec: {selector: {app: cart}}
            ''')
        write(deploy, "docker-compose.yml", '''
            services:
              web:
                build: {context: ../src/web}
                depends_on: [catalog, postgres]
            ''')
        write(deploy, "AppHost.cs", 'builder.AddProject<Projects.Ledger>("ledger-api");\n')
        self.scan = config_links.analyze([src], [deploy, src])
        self.links = {(r["service"], r["provider"], r.get("target")) for r in self.scan["references"]}

    def test_environment_addresses_from_kubernetes_and_configmaps(self):
        self.assertIn(("frontend", "cart", "CART_SERVICE_ADDR"), self.links)   # via the cartsvc Service name
        self.assertIn(("frontend", "pricing", "PRICING_URL"), self.links)      # via envFrom ConfigMap
        self.assertIn(("frontend", "redis-cart"), {(e["service"], e["host"]) for e in self.scan["external"]})
        reasons = {(u["service"], u["target"]): u["reason"] for u in self.scan["unresolved"]}
        self.assertEqual(reasons[("frontend", "AUDIT_ENDPOINT")], "config-value-unreadable")
        self.assertEqual(reasons[("cart", "ODD_URL")], "config-value-missing")
        self.assertNotIn(("frontend", "LISTEN_ADDR"), reasons)                 # the service's own address

    def test_defaults_dockerfile_templates_and_compose(self):
        self.assertIn(("cart", "catalog", "CATALOG_HOST"), self.links)         # default next to getenv
        self.assertIn(("web", "cart", "CART_HOST"), self.links)                # Dockerfile ENV, continued line
        self.assertIn(("web", "catalog", "CATALOG_HOST"), self.links)
        self.assertIn(("web", "catalog", "depends_on"), self.links)            # Compose depends_on
        self.assertNotIn("postgres", {p for _, p, _ in self.links})            # no code folder: not a service

    def test_discovery_names_nested_parts_and_events(self):
        self.assertIn(("pricing", "ledger", "ledger-api"), self.links)         # Aspire AddProject name
        self.assertEqual(self.scan["aliases"]["balancereader"], "ledger")      # nested deployable part
        self.assertNotIn("manifests-only", self.scan["aliases"])
        pubs = {(p["service"], p["topic"]) for p in self.scan["publications"]}
        subs = {(p["service"], p["topic"]) for p in self.scan["subscriptions"]}
        self.assertIn(("ledger", "PriceChangedIntegrationEvent"), pubs)
        self.assertIn(("pricing", "PriceChangedIntegrationEvent"), subs)

    def test_existing_http_reference_is_completed_not_duplicated(self):
        src = self.base / "src"
        line = {"service": "pricing", "file": str(src / "pricing/Program.cs"), "line": 1, "kind": "http", "target": None}
        scan = config_links.analyze([src], [self.base / "deploy", src], [{"references": [line]}])
        self.assertEqual((line["provider"], line["target"]), ("ledger", "ledger-api"))
        self.assertFalse([r for r in scan["references"] if r["file"] == line["file"] and r["line"] == 1])

    def test_cli_end_to_end(self):
        policy = self.base / "policy.json"
        services = ["cart", "catalog", "frontend", "ledger", "pricing", "web"]
        policy.write_text(json.dumps({"layers": {s: "app" for s in services}, "allows": {"app": ["app"]},
                                      "forbidden": []}), encoding="utf-8")
        out = self.base / "r.json"
        run = subprocess.run([sys.executable, "archguard.py", "examples/published.json", "examples/published.json",
                              "--python-root", str(self.base / "src"), "--architecture", str(policy),
                              "--config-root", str(self.base / "deploy"), "--config-root", str(self.base / "src"),
                              "--allow-unparsed", "--json-out", str(out)], cwd=ROOT, capture_output=True, timeout=300)
        self.assertIn(run.returncode, (0, 1), run.stderr[-400:])
        report = json.loads(out.read_text(encoding="utf-8"))
        kinds = {(e["consumer"], e["provider"], e["kind"]) for e in report["architecture"]["after"]["edges"]}
        self.assertIn(("frontend", "cart", "config"), kinds)
        self.assertIn(("pricing", "ledger", "event"), kinds)
        self.assertIn("redis-cart", {e["host"] for e in report["configLinks"]["external"]})




class DeclaredServiceTest(unittest.TestCase):
    """Tur 6b: a service the policy names but whose code is not scanned (a third-party daemon, C++ code)."""

    def test_policy_service_without_code_is_a_link_target_by_exact_name_only(self):
        if config_links.yaml_module() is None:
            self.skipTest("PyYAML yok: python tools/project.py api")
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp).resolve()
            write(base, "src/cart/app.py", 'import os\nFLAGS = os.getenv("FLAGD_HOST")\nRATES = os.getenv("CURRENCY_ADDR")\n')
            write(base, "src/currency/server.cpp", "int main() { return 0; }\n")
            write(base, "compose.yaml", """
                services:
                  cart:
                    build: src/cart
                    environment:
                      FLAGD_HOST: flagd
                      CURRENCY_ADDR: currency:7001
                  flagd: {image: ghcr.io/open-feature/flagd}
                """)
            # C++ code makes currency a service even without a scanner for the language; flagd has no code.
            plain = config_links.analyze([base / "src"], [base])
            self.assertEqual({r["provider"] for r in plain["references"]}, {"currency"})
            declared = config_links.analyze([base / "src"], [base], services=["cart", "currency", "flagd"])
            self.assertEqual({r["provider"] for r in declared["references"]}, {"flagd", "currency"})
            # Exact names only: "flag" is not a suffix match for a service that has no code.
            only = config_links.analyze([base / "src"], [base], services=["cart", "flag"])
            self.assertEqual({r["provider"] for r in only["references"]}, {"currency"})


class PullRequestConfigTest(unittest.TestCase):
    """Tur 6b: --config-root in PR mode reads the configuration of both revisions from Git objects."""

    def setUp(self):
        if config_links.yaml_module() is None:
            self.skipTest("PyYAML yok: python tools/project.py api")
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = Path(tmp.name).resolve()
        self.git("init", "-b", "main")
        write(self.repo, "src/frontend/app.py", 'import os\nCART = os.getenv("CART_URL")\nLEDGER = os.getenv("LEDGER_URL")\n')
        write(self.repo, "src/cart/app.py", "def handler():\n    return 1\n")
        write(self.repo, "src/ledger/app.py", "def handler():\n    return 1\n")
        write(self.repo, "compose.yaml", """
            services:
              frontend:
                build: src/frontend
                environment:
                  CART_URL: http://cart:8080
              cart: {build: src/cart}
              ledger: {build: src/ledger}
            """)
        self.policy = self.repo / "policy.json"
        self.policy.write_text(json.dumps({"layers": {"frontend": "web", "cart": "domain", "ledger": "accounting"},
                                           "allows": {"web": ["domain"], "domain": [], "accounting": []},
                                           "forbidden": []}), encoding="utf-8")
        self.commit()
        self.git("checkout", "-b", "feature")
        # The pull request changes no code: only the deployment now points LEDGER_URL at the ledger service.
        compose = self.repo / "compose.yaml"
        compose.write_text(compose.read_text(encoding="utf-8").replace(
            "CART_URL: http://cart:8080", "CART_URL: http://cart:8080\n      LEDGER_URL: http://ledger:9090"),
            encoding="utf-8")
        self.commit()

    def git(self, *args):
        subprocess.run(["git", "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                        "-c", "commit.gpgsign=false", *args], cwd=self.repo, capture_output=True, check=True)

    def commit(self):
        self.git("add", "-A")
        self.git("commit", "-m", "fixture")

    def analyze(self, *options):
        out = self.repo.parent / (self.repo.name + "-report.json")
        run = subprocess.run([sys.executable, str(ROOT / "archguard.py"), "pr", "--base", "main",
                              "--python-root", "src", "--architecture", str(self.policy), "--json-out", str(out),
                              *options], cwd=self.repo, capture_output=True, text=True, encoding="utf-8", timeout=300)
        self.addCleanup(out.unlink, missing_ok=True)
        return run, (json.loads(out.read_text(encoding="utf-8")) if out.is_file() else None)

    def test_a_link_added_only_in_configuration_fails_the_pull_request(self):
        run, report = self.analyze("--config-root", ".")
        self.assertEqual(run.returncode, 1, run.stdout + run.stderr)
        introduced = report["architecture"]["introduced"]
        self.assertEqual([(v["consumer"], v["provider"], v["rule"]) for v in introduced],
                         [("frontend", "ledger", "layer")])
        evidence, = introduced[0]["evidence"]
        # Two-sided evidence, both repository-relative: the line that reads the variable, the line that sets it.
        self.assertEqual(evidence["caller"], {"service": "frontend", "file": "src/frontend/app.py", "line": 3})
        self.assertEqual(evidence["config"]["file"], "compose.yaml")
        self.assertEqual(evidence["config"]["line"], 6)
        self.assertIn("frontend", report["configLinks"]["aliases"].values())
        before = {(e["consumer"], e["provider"]) for e in report["architecture"]["before"]["edges"]}
        self.assertEqual(before, {("frontend", "cart")})

    def test_without_configuration_the_link_stays_unseen(self):
        run, report = self.analyze()
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        self.assertEqual(report["architecture"]["introduced"], [])


class HostTest(unittest.TestCase):
    def test_any_scheme_names_its_host(self):
        self.assertEqual(config_links.host_of("redis://cache:6379"), "cache")
        self.assertEqual(config_links.host_of("amqp://guest:" + "guest@rabbitmq/x"), "rabbitmq")
        self.assertEqual(config_links.host_of("postgres://db/orders"), "db")
        self.assertEqual(config_links.host_of("http://cart:8080"), "cart")


class RedactTest(unittest.TestCase):
    def test_credentials_and_query_never_reach_the_report(self):
        import config_links
        self.assertEqual(config_links.redact("postgres://app:" + "secret@db:5432/orders?sslmode=require#x"), "postgres://db:5432/orders")
        self.assertEqual(config_links.redact("amqp://guest:guest@rabbitmq"), "amqp://rabbitmq")
        self.assertEqual(config_links.redact("app:secret@db:5432"), "db:5432")
        self.assertEqual(config_links.redact("http://cart:7070/api"), "http://cart:7070/api")
        self.assertEqual(config_links.redact("redis-cart:6379"), "redis-cart:6379")


if __name__ == "__main__":
    unittest.main()
