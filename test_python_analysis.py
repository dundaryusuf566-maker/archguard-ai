import json
from pathlib import Path
import tempfile
import unittest

import erosion
from archguard import scan_services
from python_analysis import scan_python


class PythonAnalysisTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.file = self.root / "invoice" / "handler.py"
        self.file.parent.mkdir()

    def scan(self, code):
        self.file.write_text(code, encoding="utf8")
        return scan_python(self.root, "pay", ["currency"])

    def test_named_handler_aliases_and_ignored_shadowed_reads(self):
        result = self.scan("""import archguard.events as bus
from archguard.events import subscribe as listen
raise RuntimeError("source must never run")
async def receive(event):
    alias = event
    currency = alias.get("currency")
    event.currency = "test"
    del event["currency"]
    def unrelated(event):
        print(event.currency)
    [event.currency for event in objects]
    event = other
    print(event.currency)
    bus.publish("done", {"currency": currency})
listen("pay", receive)
""")
        hit, = result["hits"]
        self.assertEqual((hit["service"], hit["field"], hit["line"], hit["subscriptionLine"]),
                         ("invoice", "currency", 6, 15))
        self.assertEqual(result["publications"][0]["topic"], "done")

    def test_inline_and_decorator_subscription(self):
        result = self.scan("""from archguard import events
@events.subscribe(topic="pay")
async def handle(msg):
    print(msg["currency"])
events.subscribe("pay", lambda payment: payment.currency)
events.subscribe("other", lambda payment: payment.currency)
events.publish(dynamic_topic, {})
""")
        self.assertEqual([(h["line"], h["subscriptionLine"]) for h in result["hits"]], [(4, 2), (5, 5)])
        self.assertEqual(len(result["subscriptions"]), 3)
        self.assertFalse(result["publications"])

    def test_import_identity_and_function_scope(self):
        result = self.scan("""from archguard.events import publish
import requests
def other(publish, requests):
    publish("fake", {})
    requests.get("https://example.test")
def rebound():
    requests = fake()
    requests.post("https://example.test")
from unrelated import subscribe
subscribe("pay", lambda e: e.currency)
publish("real", {})
""")
        self.assertFalse(result["hits"] or result["subscriptions"])
        self.assertEqual([p["topic"] for p in result["publications"]], ["real"])
        self.assertFalse([r for r in result["references"] if r["kind"] == "http"])

    def test_http_hosts_only_and_unresolved_calls(self):
        result = self.scan("""from httpx import request as send
import urllib.request
import requests as web
send("GET", "https://PAYMENTS.test:443/orders?credential=hidden")
urllib.request.urlopen("http://invoice.test:8080/orders#hidden")
web.post(url="https://{auth}@billing.test/private")
web.get(dynamic)
web.get("http://host:invalid/path")
""".replace("{auth}", "account:hidden"))
        self.assertNotIn("hidden", json.dumps(result))
        self.assertNotIn("private", json.dumps(result))
        self.assertEqual([r["target"] for r in result["references"] if r["kind"] == "http"],
                         ["payments.test", "invoice.test:8080", "billing.test", "", ""])

    def test_module_boundary_and_longest_match(self):
        result = self.scan("""from pilot.payments.schema import validate
import pilot2.payments
from .pilot.payments import local
""")
        policy = json.loads((Path(__file__).parent / "examples/architecture.json").read_bytes())
        policy["modules"]["pilot"] = "ledger"
        graph = erosion.inspect([result], policy)
        edge, = graph["edges"]
        self.assertEqual((edge["provider"], edge["kind"]), ("payments", "import"))

    def test_bad_input_and_ignored_virtual_environment(self):
        ignored = self.root / ".venv"
        ignored.mkdir()
        (ignored / "broken.py").write_text("!invalid", encoding="utf-8")
        self.scan("pass")
        unparsed, = self.scan("invalid ! syntax")["unparsed"]  # skipped and reported
        self.assertEqual((Path(unparsed["file"]).name, unparsed["line"], unparsed["reason"]),
                         ("handler.py", 1, "SyntaxError"))
        with self.assertRaises(ValueError):
            scan_python(self.root / "missing")

    def test_from_package_imports_mapped_submodules(self):
        scan = self.scan("from pilot import payments as pay, books")
        policy = json.loads((Path(__file__).parent / "examples/architecture.json").read_bytes())
        policy["modules"].update({"pilot": "reporting", "pilot.books": "ledger"})
        edges = erosion.inspect([scan], policy)["edges"]
        self.assertEqual({e["provider"] for e in edges}, {"payments", "ledger"})

    def test_python_only(self):
        self.file.write_text("from archguard.events import publish\npublish('pay', {})", encoding="utf-8")
        consumer = self.root / "ledger"
        consumer.mkdir()
        (consumer / "read.py").write_text(
            "from archguard.events import subscribe\nsubscribe('pay', lambda e: e['currency'])", encoding="utf-8")
        graph, = scan_services(None, None, "pay", ["currency"], python_root=self.root)
        self.assertEqual(graph["hits"][0]["service"], "ledger")
        self.assertEqual(graph["publications"][0]["service"], "invoice")
