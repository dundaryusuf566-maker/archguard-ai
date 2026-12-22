"""Tur 6d: Kotlin services under the JVM root: imports, HTTP, routes, Kafka topics and payload reads."""
import json
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

import kotlin_analysis

ROOT = Path(__file__).resolve().parent
ORDERS = '''
    package com.shop.orders

    import com.shop.billing.Invoice
    import org.springframework.web.bind.annotation.*

    const val PLACED = "urn:archguard:PaymentCompleted:v1"

    @FeignClient(name = "billing")
    interface BillingClient

    @RestController
    @RequestMapping("/orders")
    class OrderController(private val kafkaTemplate: KafkaTemplate<String, Any>, private val restTemplate: RestTemplate) {
        @GetMapping("/{id}")
        fun get(@PathVariable id: String) = restTemplate.getForObject("http://stock:8080/items/$id", String::class.java)

        @PostMapping
        fun place(order: Order) {
            // kafkaTemplate.send("commented-out", order)
            kafkaTemplate.send(PLACED, order)
            kafkaTemplate.send("orders-${order.id}", order)
            val note = """raw "quoted" text with kafkaTemplate.send("no", x)"""
        }
    }
'''
BILLING = '''
    package com.shop.billing

    import io.ktor.server.routing.*

    class Listener {
        @KafkaListener(topics = ["urn:archguard:PaymentCompleted:v1"], groupId = "billing")
        fun on(@Header("key") key: String, event: PaymentCompleted) {
            println(event.currency)
            val id = event?.paymentId
        }
    }

    fun Application.module() {
        routing {
            route("/invoices") {
                get("/{id}") { call.respond("x") }
                post { }
            }
            get("/health") { }
        }
    }
'''


def write(base, name, text):
    path = base / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(textwrap.dedent(text).lstrip(), encoding="utf-8")


class KotlinTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        write(self.root, "orders/src/main/kotlin/Orders.kt", ORDERS)
        write(self.root, "billing/src/main/kotlin/Billing.kt", BILLING)

    def test_records(self):
        graph = kotlin_analysis.scan_kotlin(self.root, "urn:archguard:PaymentCompleted:v1", ["currency", "amount"])
        self.assertEqual([(p["service"], p["topic"]) for p in graph["publications"]],
                         [("orders", "urn:archguard:PaymentCompleted:v1")])
        self.assertEqual([(u["service"], u["role"]) for u in graph["unresolved"]], [("orders", "publish")])
        self.assertEqual([(s["service"], s["topic"]) for s in graph["subscriptions"]],
                         [("billing", "urn:archguard:PaymentCompleted:v1")])
        self.assertEqual([(h["field"], h["line"]) for h in graph["hits"]], [("currency", 8)])
        refs = {(r["service"], r["kind"], r["target"]) for r in graph["references"]}
        self.assertIn(("orders", "http", "stock"), refs)
        self.assertIn(("orders", "http", "billing"), refs)
        self.assertIn(("orders", "import", "com.shop.billing.Invoice"), refs)
        self.assertIn(("billing", "import", "io.ktor.server.routing"), refs)
        routes = sorted((e["service"], e["method"], e["path"]) for e in graph["endpoints"])
        self.assertEqual(routes, [("billing", "GET", "/health"), ("billing", "GET", "/invoices/{id}"),
                                  ("billing", "POST", "/invoices"), ("orders", "GET", "/orders/{id}"),
                                  ("orders", "POST", "/orders")])

    def test_broken_file_is_reported_not_guessed(self):
        write(self.root, "orders/src/main/kotlin/Broken.kt", 'fun x() { val s = "open\n')
        graph = kotlin_analysis.scan_kotlin(self.root)
        self.assertEqual([u["file"].endswith("Broken.kt") for u in graph["unparsed"]], [True])

    def test_contract_change_points_at_kotlin_reader(self):
        published = json.loads((ROOT / "contracts" / "payment-completed-v1.json").read_text(encoding="utf-8"))
        proposed = dict(published, properties=dict(published["properties"], currency={"type": "integer"}))
        path = self.root / "proposed.json"
        path.write_text(json.dumps(proposed), encoding="utf-8")
        out = self.root / "report.json"
        proc = subprocess.run([sys.executable, str(ROOT / "archguard.py"), str(ROOT / "contracts" / "payment-completed-v1.json"),
                               str(path), "--java-root", str(self.root), "--json-out", str(out)],
                              capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=ROOT)
        self.assertEqual(proc.returncode, 1, proc.stderr)
        finding, = json.loads(out.read_text(encoding="utf-8"))["findings"]
        self.assertEqual(finding["change"], "type-changed")
        self.assertEqual([(c["service"], c["line"]) for c in finding["consumers"]], [("billing", 8)])
        self.assertEqual([p["service"] for p in finding["producers"]], ["orders"])


if __name__ == "__main__":
    unittest.main()
