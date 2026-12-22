"""Tur 6d: archguard init finds roots, configuration and contracts; archguard scan runs them."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import discover

ROOT = Path(__file__).resolve().parent


def write(base, files):
    for name, text in files.items():
        path = base / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")


LAYOUT = {
    "go.mod": "module example.com/shop\n\ngo 1.22\n",
    "cmd/orders/main.go": "package main\n\nfunc main() {}\n",
    "cmd/stock/main.go": "package main\n\nfunc main() {}\n",
    "internal/db/db.go": "package db\n",
    "services/mailer/package.json": '{"name": "mailer", "dependencies": {"express": "4"}}',
    "services/mailer/index.js": "const http = require('node:http');\n",
    "services/billing/package.json": '{"name": "billing", "main": "index.ts"}',
    "services/billing/src/index.ts": "export const x = 1;\n",
    "services/billing/test/index.test.ts": "export {};\n",
    "services/web/wwwroot/js/site.js": "document.title = 'x';\n",
    "package.json": '{"devDependencies": {"@playwright/test": "1"}}',
    "playwright.config.ts": "export default {};\n",
    "py/recommender/requirements.txt": "flask\n",
    "py/recommender/app.py": "print('x')\n",
    "py/recommender/tests/test_app.py": "pass\n",
    "deploy/docker-compose.yml": "services:\n  orders:\n    image: orders\n  redis:\n    image: redis\n",
    "contracts/order-placed.avsc": json.dumps({"type": "record", "name": "OrderPlaced", "namespace": "shop",
                                               "fields": [{"name": "id", "type": "string"}]}),
    "contracts/payment.json": json.dumps({"$id": "urn:shop:Payment:v1", "type": "object",
                                          "properties": {"id": {"type": "string"}}, "required": ["id"]}),
    "api/orders.proto": 'syntax = "proto3"; service Orders { rpc Get(Req) returns (Res); } message Req {} message Res {}',
}


class DiscoverTest(unittest.TestCase):
    def test_roots_services_configuration_and_contracts(self):
        with tempfile.TemporaryDirectory() as folder:
            repo = Path(folder)
            write(repo, LAYOUT)
            config = discover.discover(repo)
            self.assertEqual(config["roots"], {"--producers": "cmd", "--consumers": "services", "--python-root": "py"})
            self.assertEqual(config["services"]["go"], ["orders", "stock"])
            # tooling package.json, page scripts and tests are not services
            self.assertEqual(config["services"]["typescript"], ["billing", "mailer"])
            self.assertEqual(config["services"]["python"], ["recommender"])
            self.assertEqual(config["config"], ["."])
            self.assertEqual(config["contracts"], ["contracts"])
            self.assertEqual(config["contractKinds"], {"avro": 1, "json-schema": 1})  # the gRPC API is not an event

    def test_root_choice(self):
        self.assertEqual(discover.choose_root({"src/a", "src/b"})[:2], ("src", ["a", "b"]))
        self.assertEqual(discover.choose_root({"cmd/a", "cmd/b"})[0], "cmd")
        root, covered, uncovered, grouped = discover.choose_root({"src/a", "src/b", "tools/x/y"})
        self.assertEqual(root, "src")
        self.assertEqual(uncovered, ["tools/x/y"])
        root, covered, _, grouped = discover.choose_root({"src/accounts/a", "src/accounts/b", "src/web"})
        self.assertEqual((root, covered), ("src", ["accounts", "web"]))
        self.assertTrue(grouped)
        self.assertEqual(discover.choose_root({"x/a"}, preferred={"x"})[0], "x")

    def test_services_under_several_parents_get_several_roots(self):
        with tempfile.TemporaryDirectory() as folder:
            repo = Path(folder)
            write(repo, {"services/orders/requirements.txt": "x\n", "services/orders/app.py": "x = 1\n",
                         "services/stock/requirements.txt": "x\n", "services/stock/app.py": "x = 1\n",
                         "workers/mailer/requirements.txt": "x\n", "workers/mailer/app.py": "x = 1\n",
                         "workers/reports/requirements.txt": "x\n", "workers/reports/app.py": "x = 1\n"})
            config = discover.discover(repo)
            self.assertEqual(config["roots"]["--python-root"], ["services", "workers"])
            self.assertEqual(config["services"]["python"], ["mailer", "orders", "reports", "stock"])
            self.assertNotIn("python", config["uncovered"])

    def test_init_writes_once_and_scan_checks_a_branch(self):
        with tempfile.TemporaryDirectory() as folder:
            repo = Path(folder)
            write(repo, {k: v for k, v in LAYOUT.items() if not k.startswith(("api/", "deploy/"))})

            def git(*args):
                subprocess.run(["git", "-c", "user.name=T", "-c", "user.email=t@example.invalid",
                                "-c", "commit.gpgsign=false", *args], cwd=repo, check=True, capture_output=True)

            def cli(*args):
                return subprocess.run([sys.executable, str(ROOT / "archguard_cli.py"), *args], cwd=repo,
                                      capture_output=True, text=True, encoding="utf-8", errors="replace")
            init = cli("init")
            self.assertEqual(init.returncode, 0, init.stderr)
            config = json.loads((repo / "archguard.json").read_text(encoding="utf-8"))
            policy = json.loads((repo / "archguard-architecture.json").read_text(encoding="utf-8"))
            self.assertEqual(sorted(policy["layers"]), ["billing", "mailer", "orders", "recommender", "stock"])
            self.assertEqual(cli("init").returncode, 2)  # never overwrites without --force
            git("init", "-b", "main")
            git("add", "-A")
            git("commit", "-m", "v1")
            git("checkout", "-b", "feature")
            avsc = repo / "contracts" / "order-placed.avsc"
            avsc.write_text(json.dumps({"type": "record", "name": "OrderPlaced", "namespace": "shop",
                                        "fields": [{"name": "id", "type": "long"}]}), encoding="utf-8")
            git("commit", "-am", "v2")
            scan = cli("scan", "--base", "main", "--allow-unparsed")
            self.assertEqual(scan.returncode, 1, scan.stdout + scan.stderr)
            report = json.loads((repo / "archguard-report" / "report.json").read_text(encoding="utf-8"))
            finding, = report["findings"]
            self.assertEqual((finding["contract"], finding["change"]), ("shop.OrderPlaced", "type-changed"))
            for name in ("report.sarif", "impact-map.html", "dashboard.html"):
                self.assertTrue((repo / "archguard-report" / name).is_file(), name)
            self.assertEqual(config["compatibility"], "FULL")


if __name__ == "__main__":
    unittest.main()
