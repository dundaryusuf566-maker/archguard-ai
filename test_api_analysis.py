import json
from pathlib import Path
import tempfile
import unittest

from api_analysis import dependencies, Inventory
from api_links import breaking, links
from publish_report import summary
import erosion

ROOT = Path(__file__).resolve().parent / "examples"
POLICY = json.loads((ROOT / "architecture.json").read_bytes())


class ApiTests(unittest.TestCase):
    def setUp(self):
        try:
            dependencies()
        except ValueError as exc:
            self.skipTest(str(exc))
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def scan(self, files):
        for name, data in files.items():
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(data, encoding="utf8")
        inv = Inventory(self.root, Path("apis"), POLICY)
        links(inv, inv, publish=True)
        return inv

    def test_demo(self):
        old, new = [Inventory(ROOT / "api" / version, Path(version), POLICY)
                    for version in ("published", "proposed")]
        links(new, new, publish=True)
        findings = list(breaking(old, new, [new.graph]))
        self.assertEqual(len(findings), 3)
        self.assertNotIn("isteğe bağlı oldu", summary(findings))
        self.assertEqual({f["protocol"]: f["impact"]["direct"] for f in findings},
                         {"grpc": ["invoice"], "graphql": ["reporting"], "rest": ["notifications"]})
        self.assertEqual({f["protocol"]: f["producers"][0]["line"] for f in findings},
                         {"grpc": 4, "graphql": 6, "rest": 6})
        self.assertEqual(erosion.inspect([new.graph], POLICY)["dependencies"], 4)
        self.assertEqual(list(breaking(old, old, [old.graph])), [])

    def test_rest_specificity_privacy_and_ambiguous_routes(self):
        spec = {"openapi": "3.1.0", "paths": {p: {"get": {"responses": {"200": {"description": "ok"}}}}
                                              for p in ("/items/{id}", "/items/latest", "/items/{code}")}}
        inv = self.scan({"ledger/openapi.json": json.dumps(spec),
                         "billing/client.py": """import requests as r
r.get("https://ledger.test/items/latest?secret=hidden")
r.get("https://ledger.test/items/hidden")
r.post("https://ledger.test/items/latest")
r.get(dynamic)
def other(r):
    r.get("https://ledger.test/items/latest")
"""})
        after = erosion.inspect([inv.graph], POLICY)
        self.assertEqual([e["target"] for e in after["edges"]], ["GET /items/latest"])
        self.assertEqual(len(after["unresolvedReferences"]), 3)
        self.assertNotIn("hidden", json.dumps(after))

    def test_openapi_local_refs_and_compatibility(self):
        path = "ledger/openapi.yaml"
        src = """openapi: 3.0.3
paths:
  /items:
    get:
      responses:
        '200':
          content:
            application/json:
              schema: {$ref: '#/components/schemas/Item'}
components:
  schemas:
    Item:
      type: object
      properties:
        cost: {type: integer}
"""
        before = self.scan({path: src})
        compatible = self.scan({path: src + "        note: {type: string}\n"})
        self.assertFalse(list(breaking(before, compatible, [])))
        changed = self.scan({path: src.replace("integer", "string")})
        issue, = breaking(before, changed, [])
        self.assertIn("cost", issue["change"])
        for bad in (src.replace("#/components", "https://example.invalid/components"), src + "paths: {}\n"):
            with self.assertRaises(ValueError):
                self.scan({path: bad})

    def test_graphql_field_selection_and_alias(self):
        old = self.scan({"billing/schema.graphqls": "type Query { bill: Bill } type Bill { total: Int id: ID }",
                         "invoice/read.gql": "{ bill { id } }",
                         "reporting/read.gql": "query { b: bill { amount: total } }"})
        new = self.scan({"billing/schema.graphqls": "type Query { bill: Bill } type Bill { id: ID }"})
        issue, = breaking(old, new, [new.graph])
        self.assertEqual(issue["impact"]["direct"], ["reporting"])
        self.assertEqual(issue["field"], "Bill.total")
        self.assertEqual(issue["impact"]["edges"][0]["subscriber"]["file"], "apis/reporting/read.gql")

    def test_graphql_ambiguous_owner(self):
        inv = self.scan({"invoice/a.gql": "type Query { id: ID }", "billing/b.gql": "type Query { id: ID }",
                         "reporting/get.gql": "{ id }"})
        after = erosion.inspect([inv.graph], POLICY)
        self.assertFalse(after["edges"])
        self.assertEqual(len(after["unresolvedReferences"]), 1)

    def test_grpc_number_change_and_removed_method(self):
        service = 'syntax="proto3"; import "payments/types.proto"; service Pay { rpc Get (Id) returns (Id); }'
        msg = 'syntax="proto3"; message Id { string id = 1; }'
        old = self.scan({"payments/pay.proto": service, "payments/types.proto": msg,
                         "billing/read.py": "import pay_pb2_grpc as api\nc = api.PayStub(channel)\nc.Get(req)"})
        new = self.scan({"payments/types.proto": msg.replace("1;", "2;")})
        issue, = breaking(old, new, [new.graph])
        self.assertIn("Id.id", issue["change"])
        removed = self.scan({"payments/pay.proto": 'syntax="proto3"; service Pay {}'})
        issue, = breaking(old, removed, [removed.graph])
        self.assertEqual(issue["impact"]["direct"], ["billing"])
        self.assertEqual(erosion.inspect([removed.graph], POLICY)["dependencies"], 0)

    def test_framework_route_and_indirect_service(self):
        self.scan({"reporting/use.py": "import requests\nrequests.get('https://billing.test/order/7')",
                   "invoice/use.py": "import requests\nrequests.get('https://reporting.test/status')"})
        old, new = [Inventory(self.root, Path("api"), POLICY) for _ in range(2)]
        endpoint = dict(service="billing", method="GET", path="/order/{id}", file="lib.rs", line=4)
        status = dict(service="reporting", method="GET", path="/status", file="Api.cs", line=3)
        old.add_routes([dict(endpoints=[endpoint, status])])
        new.add_routes([dict(endpoints=[status])])
        links(new, new, publish=True)
        issue, = breaking(old, new, [new.graph])
        self.assertEqual(issue["impact"]["degree"], {"reporting": 1, "invoice": 2})

    def test_malformed_input(self):
        with self.assertRaises(ValueError):
            self.scan({"invoice/a.gql": "query {"})
