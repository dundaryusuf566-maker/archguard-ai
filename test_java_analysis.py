import json
from pathlib import Path
import tempfile
import unittest

import erosion
from archguard import scan_services
from blast_radius import analyze_impact, event_graph
from java_analysis import compiler, scan_java

EXAMPLES = Path(__file__).resolve().parent / "examples"


@unittest.skipUnless(compiler(), "JDK required for Java AST")
class JavaAnalysisTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.file = self.root / "billing/src/main/java/App.java"
        self.file.parent.mkdir(parents=True)

    def scan(self, source):
        self.file.write_text(source, encoding="utf8")
        return scan_java(self.root, "pay", ["currency"])

    def test_kafka_hits_imports_and_shadowing(self):
        scan = self.scan("""import org.springframework.kafka.annotation.KafkaListener;
import org.springframework.kafka.core.KafkaTemplate;
import org.springframework.messaging.handler.annotation.Header;
class Handler {
    static final String TOPIC = "pay";
    KafkaTemplate<String, Object> bus;
    static { if (true) throw new Error("never execute"); }
    @KafkaListener(topics={TOPIC,"other"})
    void receive(@Header("key") String key, Payment event) {
        event.currency = other.currency;
        consume(event.getCurrency(), event.currency(), event.get("currency"), event.currency);
        bus.send("invoice", key, event);
    }
    void shadow(Fake bus) { bus.send("wrong", null); this.bus.send("real", null); }
    void dynamic(String name) { bus.send(name, null); }
    @KafkaListener(topics="${orders.topic}")
    void configured(Object unknown) {}
}""")
        self.assertEqual([s["topic"] for s in scan["subscriptions"]], ["pay", "other"])
        self.assertEqual([s["topic"] for s in scan["publications"]], ["invoice", "real"])
        self.assertEqual(len(scan["hits"]), 4)
        for hit in scan["hits"]:
            self.assertEqual((hit["field"], hit["line"], hit["subscriptionLine"]), ("currency", 11, 8))

    def test_spring_web_and_routes(self):
        scan = self.scan("""import org.springframework.web.bind.annotation.*;
import org.springframework.web.client.RestTemplate;
import org.springframework.web.client.RestClient;
import org.springframework.web.reactive.function.client.WebClient;
import org.springframework.cloud.openfeign.FeignClient;
@FeignClient(name="payments",url="https://payments.test:443/private?token=hidden")
interface PaymentApi {}
@FeignClient(name="ledger")
interface LedgerApi {}
@RestController @RequestMapping("/billing")
class Api {
    RestTemplate http;
    WebClient client;
    @GetMapping(path={"/status","/ready"})
    String status() {
        http.getForObject("https://{auth}@PAYMENTS.test:8443/status?token=hidden", String.class);
        client.get().uri("http://ledger.test:80/path").retrieve();
        return "ok";
    }
    @PostMapping
    void update(RestClient rest, String path) { rest.post().uri(path); }
    @RequestMapping(path="/entry",method={RequestMethod.PATCH,RequestMethod.DELETE})
    void change() {}
    void fake(Fake http) { http.getForObject("http://fake.test", String.class); }
}
""".replace("{auth}", "user:hidden"))
        self.assertNotIn("hidden", json.dumps(scan))
        self.assertEqual([r["target"] for r in scan["references"] if r["kind"] == "http"],
                         ["payments.test", "ledger", "payments.test:8443", "ledger.test", ""])
        graph = erosion.inspect([scan], json.loads((EXAMPLES / "architecture.json").read_bytes()))
        self.assertTrue(any(e["target"] == "ledger" and e["provider"] == "ledger" for e in graph["edges"]))
        self.assertEqual([(r["method"], r["path"]) for r in scan["endpoints"]],
                         [("GET", "/billing/status"), ("GET", "/billing/ready"), ("POST", "/billing"),
                          ("PATCH", "/billing/entry"), ("DELETE", "/billing/entry")])

    def test_no_match_from_unrelated_types(self):
        scan = self.scan("""import other.KafkaListener;
import other.KafkaTemplate;
import other.RestTemplate;
class App {
    KafkaTemplate bus;
    @KafkaListener(topics="pay")
    void listen(RestTemplate http) {
        bus.send("wrong", null);
        http.getForObject("http://fake.test", String.class);
    }
}""")
        self.assertFalse(scan["subscriptions"] or scan["publications"])
        self.assertEqual({r["kind"] for r in scan["references"]}, {"import"})

    def test_invalid_input_and_generated_files(self):
        generated = self.root / "billing/target/Generated.java"
        generated.parent.mkdir()
        generated.write_text("broken !", encoding="utf-8")
        self.scan("class App {}")
        broken = self.scan("class App { ! }")
        unparsed, = broken["unparsed"]  # skipped and reported, never scanned from a recovered tree
        self.assertEqual((Path(unparsed["file"]).name, unparsed["line"]), ("App.java", 1))
        self.assertEqual(broken["publications"] + broken["references"], [])
        with self.assertRaises(ValueError):
            scan_java(self.root / "missing")

    def test_four_language_impact(self):
        topic = "urn:archguard:PaymentCompleted:v1"
        scans = scan_services(EXAMPLES / "four-language/ts", EXAMPLES / "producers", topic, ["currency"],
                              python_root=EXAMPLES / "trilingual/python", java_root=EXAMPLES / "four-language/java")
        pubs = [item for scan in scans for item in scan["publications"]]
        subs = [item for scan in scans for item in scan["subscriptions"]]
        finding = dict(contract=topic, producers=[p for p in pubs if p["topic"] == topic],
                       consumers=[h for scan in scans for h in scan["hits"] if h["topic"] == topic])
        impact = analyze_impact(finding, event_graph(pubs, subs))
        self.assertEqual(impact["degree"], {"invoice": 1, "ledger": 2, "notifications": 3, "reporting": 4})
        snapshot = erosion.inspect(scans, json.loads((EXAMPLES / "architecture.json").read_bytes()))
        self.assertEqual((snapshot["dependencies"], snapshot["noncompliant"], snapshot["score"]), (8, 6, 25))
        self.assertEqual(snapshot["endpoints"][0]["path"], "/notifications/status")
        self.assertTrue(any(e["kind"] == "import" and e["consumer"] == "notifications"
                            and e["provider"] == "invoice" for e in snapshot["edges"]))
