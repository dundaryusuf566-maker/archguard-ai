import json
from pathlib import Path
import tempfile
import unittest

import erosion
from archguard import scan_services
from blast_radius import analyze_impact, event_graph
from csharp_analysis import parser as csharp_parser
from java_analysis import compiler
from rust_analysis import parser, scan_rust

EXAMPLES = Path(__file__).resolve().parent / "examples"


class RustTests(unittest.TestCase):
    def setUp(self):
        try:
            parser()
        except ValueError as exc:
            self.skipTest(str(exc))
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def put(self, name, source):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(source, encoding="utf8")

    def test_clients_aliases_shadowing_and_routes(self):
        self.put("audit/lib.rs", '''use reqwest::Client as Http;
use axum::{Router as Api, routing::get as read};
#[actix_web::post("/reports")]
async fn handler() {}
fn routes() {
    let app = Api::new();
    app.route("/users", read(handler).post(handler));
    actix_web::App::new().route("/search", actix_web::web::get().to(handler));
    let c = Http::new();
    c.get(r#"https://billing.test:443/payment?hidden=1"#);
    { let c = Other::new(); c.get("https://unrelated.test"); }
    c.post(dynamic);
    run(|c| c.get("https://unrelated.test"));
    // reqwest::get("https://comment.test");
}''')
        scan = scan_rust(self.root)
        self.assertNotIn("hidden", json.dumps(scan))
        self.assertEqual([r["target"] for r in scan["references"] if r["kind"] == "http"],
                         ["billing.test", ""])
        self.assertEqual([(e["method"], e["path"]) for e in scan["endpoints"]],
                         [("POST", "/reports"), ("GET", "/users"), ("POST", "/users"), ("GET", "/search")])

    def test_kafka_evidence_and_ambiguity(self):
        self.put("audit/lib.rs", '''use rdkafka::consumer::StreamConsumer;
async fn listen(c: &StreamConsumer) {
    c.subscribe(&["pay"])?;
    let msg = c.recv().await?;
    let record: Payment = serde_json::from_slice(msg.payload().unwrap())?;
    save(record.currency);
    c.subscribe(&["pay", "other"])?;
    let msg = c.recv().await?;
    let record: Payment = serde_json::from_slice(msg.payload().unwrap())?;
    save(record.currency);
    other.subscribe(&["ignored"]);
}''')
        scan = scan_rust(self.root, "pay", ["currency"])
        self.assertEqual([s["topic"] for s in scan["subscriptions"]], ["pay", "pay", "other"])
        self.assertEqual([(h["subscriptionLine"], h["line"]) for h in scan["hits"]], [(3, 6)])

    def test_local_manifests_only(self):
        self.put("audit/Cargo.toml", '''[dependencies]
alias = { package = "archive-client", path = "../archive" }
external = "1"
outside = { path = "../../other" }
''')
        self.put("archive/Cargo.toml", '[package]\nname = "archive-client"')
        self.put("target/bad.rs", "broken(")
        scan = scan_rust(self.root)
        self.assertEqual([(r["provider"], r["line"]) for r in scan["references"]],
                         [("archive", 2), ("", 4)])
        self.put("audit/lib.rs", "fn bad(")
        unparsed, = scan_rust(self.root)["unparsed"]  # skipped and reported
        self.assertEqual((unparsed["service"], unparsed["line"]), ("audit", 1))

    @unittest.skipUnless(compiler(), "JDK required for six languages")
    def test_six_languages(self):
        try:
            csharp_parser()
        except ValueError as exc:
            self.skipTest(str(exc))
        topic = "urn:archguard:PaymentCompleted:v1"
        scans = scan_services(EXAMPLES / "six-language/ts", EXAMPLES / "producers", topic, ["currency"],
                              python_root=EXAMPLES / "trilingual/python", java_root=EXAMPLES / "four-language/java",
                              csharp_root=EXAMPLES / "five-language/csharp", rust_root=EXAMPLES / "six-language/rust")
        pubs = [p for scan in scans for p in scan["publications"]]
        subs = [s for scan in scans for s in scan["subscriptions"]]
        finding = dict(contract=topic, producers=[p for p in pubs if p["topic"] == topic],
                       consumers=[h for scan in scans for h in scan["hits"] if h["topic"] == topic])
        impact = analyze_impact(finding, event_graph(pubs, subs))
        self.assertEqual(impact["degree"], dict(invoice=1, ledger=2, notifications=3, billing=4,
                                                refunds=5, audit=5, reporting=6))
        graph = erosion.inspect(scans, json.loads((EXAMPLES / "architecture.json").read_bytes()))
        self.assertEqual((graph["dependencies"], graph["noncompliant"], graph["score"]), (16, 12, 25))
        self.assertIn(("audit", "archive", "cargo"), [(e["consumer"], e["provider"], e["kind"])
                                                      for e in graph["edges"]])
