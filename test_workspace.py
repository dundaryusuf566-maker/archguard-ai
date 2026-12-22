import contextlib
import io
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

import archguard
from api_analysis import dependencies
from tools.workspace_demo import prepare, git, commit, EXAMPLES
from workspace_analysis import analyze


class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.manifest = prepare(self.root)
        self.config = json.loads(self.manifest.read_bytes())
        self.policy = json.loads((EXAMPLES / "architecture.json").read_bytes())
        self.catalog = json.loads((EXAMPLES / "services.json").read_bytes())
        self.cache = self.root / "cache"

    def check(self):
        self.manifest.write_text(json.dumps(self.config), encoding="utf-8")
        with contextlib.redirect_stdout(io.StringIO()):
            return analyze(self.manifest, self.policy, self.catalog, self.cache)

    def test_workspace_impact_and_incremental_rescan(self):
        report = self.check()
        with contextlib.redirect_stdout(io.StringIO()):
            parallel = analyze(self.manifest, self.policy, self.catalog, workers=3)
        self.assertEqual(parallel, report)
        self.assertEqual(report["result"], "FAILED")
        item, = report["findings"]
        self.assertEqual(item["impact"]["degree"], {"invoice": 1, "ledger": 2, "reporting": 3})
        self.assertEqual(item["producers"][0]["repository"], "checkout")
        self.assertEqual(item["consumers"][0]["file"], "accounting/python/invoice/consumer.py")
        self.assertEqual(report["workspace"]["crossRepositoryEdges"], 4)
        self.assertEqual(report["workspace"]["services"]["reporting"]["team"], "Data")
        self.assertNotIn(str(self.root), json.dumps(report))
        self.assertEqual(report["workspace"]["cache"], dict(misses=4, reused=4, hits=0))
        client = self.root / "analytics/ts/viewer/listener.ts"
        client.write_text("// removed", encoding="utf-8")
        with patch.object(archguard, "revision_scan", side_effect=AssertionError):
            warm = self.check()
            self.assertEqual(warm["workspace"]["cache"]["hits"], 4)
            self.assertEqual(warm["findings"], report["findings"])
        commit(self.root / "analytics")
        changed = self.check()
        self.assertEqual(changed["workspace"]["cache"]["misses"], 1)
        self.assertEqual(changed["workspace"]["cache"]["hits"], 3)
        self.assertNotIn("reporting", changed["findings"][0]["impact"]["degree"])
        self.assertIn("reporting", changed["workspace"]["services"])
        for p in self.cache.glob("*.json"):
            p.write_text("invalid", encoding="utf-8")
        self.assertEqual(self.check()["workspace"]["cache"]["misses"], 4)

    def test_collision_and_paths(self):
        row = self.config["repositories"][2]
        row["services"]["viewer"] = "invoice"
        with self.assertRaisesRegex(ValueError, "invoice"):
            self.check()
        row["roots"]["typescript"] = "../other"
        with self.assertRaises(ValueError):
            self.check()
        row["roots"]["typescript"] = "missing"
        with self.assertRaisesRegex(ValueError, "missing|typescript"):
            self.check()
        row["id"] = "accounting"
        with self.assertRaises(ValueError):
            self.check()

    def test_architecture_only_and_removed_contract(self):
        checkout = self.root / "checkout"
        row = self.config["repositories"][0]
        row["base"] = "HEAD"
        report = self.check()
        self.assertEqual(report["result"], "PASSED")
        self.assertEqual(report["architecture"]["introduced"], [])
        git(checkout, "branch", "current")
        row["base"] = "current"
        (checkout / "contracts/payment.json").unlink()
        commit(checkout)
        issue, = self.check()["findings"]
        self.assertEqual(issue["change"], "deleted")
        self.assertEqual(issue["impact"]["direct"], ["invoice"])

    def test_cross_repository_api_and_client_ownership(self):
        try:
            dependencies()
        except ValueError as exc:
            self.skipTest(str(exc))
        self.config["repositories"] = self.config["repositories"][:2]
        for cfg in self.config["repositories"]:
            cfg["roots"] = {"api": "api"}
        provider, consumer = self.root / "checkout", self.root / "accounting"
        for service in ["payments", "billing", "ledger"]:
            shutil.copytree(EXAMPLES / "api/published" / service, provider / "api" / service)
        for service in ["invoice", "reporting", "notifications"]:
            shutil.copytree(EXAMPLES / "api/published" / service, consumer / "api" / service)
        commit(provider)
        commit(consumer)
        git(provider, "branch", "released")
        self.config["repositories"][0]["base"] = "released"
        for service in ["payments", "billing", "ledger"]:
            shutil.copytree(EXAMPLES / "api/proposed" / service, provider / "api" / service, dirs_exist_ok=True)
        commit(provider)
        report = self.check()
        self.assertEqual(report["workspace"]["crossRepositoryEdges"], 4)
        self.assertEqual({item["protocol"] for item in report["findings"]}, {"rest", "graphql", "grpc"})
        for item in report["findings"]:
            self.assertEqual(item["producers"][0]["repository"], "checkout")
            self.assertEqual(item["consumers"][0]["repository"], "accounting")
            self.assertEqual(len(item["impact"]["edges"]), 1)
        self.assertFalse(self.cache.exists())


class WorkspaceConfigTest(unittest.TestCase):
    """Tur 6b: a "config" root per repository; configuration in one repository links services of two."""

    def test_link_set_in_configuration_crosses_repositories(self):
        import config_links
        if config_links.yaml_module() is None:
            self.skipTest("PyYAML yok: python tools/project.py api")
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        web, books = root / "web", root / "books"
        for repo in (web, books):
            repo.mkdir()
            git(repo, "init", "-b", "main")
        (web / "python/frontend").mkdir(parents=True)
        (web / "python/frontend/app.py").write_text('import os\nLEDGER = os.getenv("LEDGER_URL")\n', encoding="utf-8")
        (web / "deploy").mkdir()
        compose = web / "deploy/compose.yaml"
        compose.write_text("services:\n  frontend:\n    environment:\n      MODE: demo\n", encoding="utf-8")
        commit(web)
        compose.write_text("services:\n  frontend:\n    environment:\n      LEDGER_URL: http://ledger:9090\n",
                           encoding="utf-8")
        commit(web)
        (books / "python/ledger").mkdir(parents=True)
        (books / "python/ledger/app.py").write_text("def handler():\n    return 1\n", encoding="utf-8")
        commit(books)
        manifest = root / "workspace.json"
        manifest.write_text(json.dumps({"repositories": [
            {"id": "web", "path": "web", "base": "HEAD~1", "roots": {"python": "python", "config": "deploy"}},
            {"id": "books", "path": "books", "roots": {"python": "python"}}]}), encoding="utf-8")
        policy = {"layers": {"frontend": "web", "ledger": "accounting"}, "allows": {"web": [], "accounting": []},
                  "forbidden": []}
        catalog = {"frontend": {"team": "Web", "criticality": "standard"},
                   "ledger": {"team": "Accounting", "criticality": "critical"}}
        with contextlib.redirect_stdout(io.StringIO()):
            report = analyze(manifest, policy, catalog)
        self.assertEqual(report["result"], "FAILED")
        violation, = report["architecture"]["introduced"]
        self.assertEqual((violation["consumer"], violation["provider"], violation["rule"]), ("frontend", "ledger", "layer"))
        evidence, = violation["evidence"]
        self.assertEqual(evidence["caller"]["file"], "web/python/frontend/app.py")
        self.assertEqual(evidence["config"]["file"], "web/deploy/compose.yaml")
        self.assertNotIn(str(root), json.dumps(report))
        row = json.loads(manifest.read_text(encoding="utf-8"))
        row["repositories"][0]["roots"]["config"] = "../elsewhere"
        manifest.write_text(json.dumps(row), encoding="utf-8")
        with self.assertRaises(ValueError):
            analyze(manifest, policy, catalog)
