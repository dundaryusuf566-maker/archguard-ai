import json
from pathlib import Path
import tempfile
import unittest

from archguard import scan_services
import erosion


ROOT = Path(__file__).resolve().parent / "examples"
POLICY = json.loads((ROOT / "architecture.json").read_bytes())


class DependencyTests(unittest.TestCase):
    def test_cross_language_graph(self):
        scans = scan_services(ROOT / "multilang/ts", ROOT / "multilang/go")
        graph = erosion.inspect(scans, POLICY)
        self.assertEqual(graph["score"], 40)
        self.assertEqual({(e["consumer"], e["kind"], e["provider"]) for e in graph["edges"]}, {
            ("billing", "event", "payments"), ("reporting", "import", "billing"),
            ("ledger", "import", "payments"), ("ledger", "http", "billing"),
            ("billing", "http", "ledger")})
        self.assertEqual(len([v for v in graph["violations"] if v["rule"] == "cycle"]), 2)
        db, = graph["databases"]
        self.assertEqual(db["services"], ["billing", "payments"])
        self.assertEqual({v["line"] for v in db["evidence"]}, {4, 14})
        self.assertEqual(graph["unresolvedReferences"], [])

    def test_shadowing_dynamic_calls_and_redaction(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            service = root / "billing"
            service.mkdir()
            (service / "test.ts").write_text('''
import { Client as Pg } from "pg";
function fake(fetch: Function) { fetch("https://ledger.test/fake"); }
fetch("https://{test_auth}@payments.test:443/orders?key=sensitive");
fetch(dynamicUrl);
new Pg({connectionString:"postgres://{test_auth}@db.test/orders?token=sensitive"});
new Pg({connectionString:"postgres://other.test/orders", ...unknown});
'''.replace('{test_auth}', 'fixture:sensitive'), encoding="utf-8")
            (service / "client.go").write_text('''
package billing
import ( h "net/http"; db "database/sql" )
func fake(h Mock) { h.Get("https://ledger.test/fake") }
func real() {
 h.Get("https://payments.test/orders?secret=sensitive")
 db.Open("pgx", "postgres://{test_auth}@db.test/orders")
}
'''.replace('{test_auth}', 'fixture:sensitive'), encoding="utf-8")
            scans = scan_services(root, root)
            self.assertNotIn("sensitive", json.dumps(scans))
            graph = erosion.inspect(scans, POLICY)
            edge, = graph["edges"]
            self.assertEqual(edge["provider"], "payments")
            self.assertEqual(len(edge["evidence"]), 2)
            self.assertEqual(len(graph["unresolvedReferences"]), 2)
            db, = graph["databases"]
            self.assertEqual(db["services"], ["billing"])
            self.assertEqual(len(db["evidence"]), 2)

    def test_binding_specificity_and_unknown_hosts(self):
        policy = dict(POLICY, modules={"org": "invoice", "org/pkg": "payments"})
        refs = [dict(service="billing", file="a.go", line=1, kind=kind, target=target)
                for kind, target in [("import", "org/pkg/sub"), ("import", "org/pkg2"),
                                     ("import", "org2/pkg"), ("http", "other.test")]]
        graph = erosion.inspect([dict(publications=[], subscriptions=[], references=refs)], policy)
        self.assertEqual({e["provider"] for e in graph["edges"]}, {"invoice", "payments"})
        self.assertEqual(len(graph["unresolvedReferences"]), 1)
        with self.assertRaises(ValueError):
            erosion.validate(dict(policy, hosts={"other.test": "missing"}))

    def test_mixed_cycle_and_shared_database_delta(self):
        scan = dict(publications=[dict(service="payments", topic="order")],
                    subscriptions=[dict(service="billing", topic="order")], references=[])
        for service in ("payments", "billing"):
            scan["references"].append(dict(service=service, file="db.go", line=1,
                                           kind="database", target="db.test:5432/orders"))
        base = erosion.inspect([scan], POLICY)
        self.assertEqual(base["score"], 100)
        self.assertEqual(base["dependencies"], 1)
        scan["references"].pop()
        scan["references"].append(dict(service="payments", file="a.go", line=1,
                                       kind="http", target="billing.test"))
        delta = erosion.compare_snapshots(base, erosion.inspect([scan], POLICY))
        self.assertEqual({v["kind"] for v in delta["introduced"] if v["rule"] == "cycle"}, {"event", "http"})
        self.assertEqual(len(delta["removedSharing"]), 2)
