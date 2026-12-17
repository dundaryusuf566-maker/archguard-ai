import json
from pathlib import Path
import tempfile
import unittest

import erosion
from archguard import scan_services
from blast_radius import analyze_impact, event_graph
from csharp_analysis import parser, scan_csharp
from java_analysis import compiler

EXAMPLES = Path(__file__).resolve().parent / "examples"
POLICY = json.loads((EXAMPLES / "architecture.json").read_bytes())


def available():
    try:
        parser()
        return True
    except ValueError:
        return False


@unittest.skipUnless(available(), "Install the optional parser with tools/project.py csharp")
class CSharpTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def put(self, path, value):
        file = self.root / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(value, encoding="utf8")

    def test_consumers_and_publishers(self):
        self.put("archguard-topics.json", json.dumps({"Pilot.Paid": "paid", "Pilot.Result": "done"}))
        self.put("billing/Bill.cs", """using MassTransit;
namespace Pilot;
class Bill : IConsumer<Paid> {
    public async Task Consume(ConsumeContext<Paid> ctx) {
        var p = ctx.Message;
        p.Currency = "WRITE";
        var x = ctx.Message.Currency;
        await ctx.Publish(new Result(p.Currency));
    }
    public Task Other(Fake ctx) => ctx.Publish(new Result("ignored"));
}""")
        scan = scan_csharp(self.root, "paid", ["currency"])
        self.assertEqual([(h["line"], h["subscriptionLine"]) for h in scan["hits"]], [(7, 4), (8, 4)])
        self.assertEqual([s["topic"] for s in scan["subscriptions"]], ["paid"])
        self.assertEqual([s["topic"] for s in scan["publications"]], ["done"])

    def test_http_and_controller(self):
        self.put("billing/Api.cs", """using System.Net.Http;
using Microsoft.AspNetCore.Mvc;
[ApiController, Route("api/[controller]")]
class BillController(HttpClient http) : ControllerBase {
    [HttpGet("{id}")] public Task Read() => http.GetAsync("https://{auth}@PAYMENTS.test:443/a?key=hidden");
    [HttpPost, Route("new")] public Task Write(string url) => http.PostAsync(url, null);
    public Task Other(Fake http) => http.GetAsync("https://fake.example");
}""".replace("{auth}", "user:hidden"))
        scan = scan_csharp(self.root)
        self.assertEqual([(r["method"], r["path"]) for r in scan["endpoints"]],
                         [("GET", "/api/Bill/{id}"), ("POST", "/api/Bill/new")])
        self.assertNotIn("hidden", json.dumps(scan))
        graph = erosion.inspect([scan], POLICY)
        self.assertEqual([e["provider"] for e in graph["edges"]], ["payments"])
        self.assertEqual(len(graph["unresolvedReferences"]), 1)

    def test_web_sdk_groups(self):
        self.put("billing/Api.csproj", """<Project Sdk="Microsoft.NET.Sdk.Web">
<PropertyGroup><ImplicitUsings>enable</ImplicitUsings></PropertyGroup></Project>""")
        self.put("billing/Program.cs", """var builder = WebApplication.CreateBuilder(args);
var app = builder.Build();
var api = app.MapGroup("/api");
api.MapPost("/v1", async (HttpClient client) => await client.PostAsync("http://ledger.test:81", null));
app.MapGet("/ready", () => "OK");
""")
        scan = scan_csharp(self.root)
        self.assertEqual([r["path"] for r in scan["endpoints"]], ["/api/v1", "/ready"])
        self.assertEqual(scan["references"][0]["target"], "ledger.test:81")

    def test_rabbit_exchange_binding(self):
        self.put("billing/Producer.cs", """using RabbitMQ.Client;
class Producer(IModel bus) {
   void Publish() {
      bus.BasicPublish("sales", "order", null, bytes);
      bus.BasicPublish("unrelated", "order", null, bytes);
   }
}""")
        self.put("ledger/Consumer.cs", """using RabbitMQ.Client;
class Consumer(IChannel ch) {
   void Listen() {
      ch.QueueBindAsync(queue:"inbox", exchange:"sales", routingKey:"order");
      ch.BasicConsumeAsync("inbox", false, listener);
   }
}""")
        scan = scan_csharp(self.root)
        edge, = erosion.inspect([scan], POLICY)["edges"]
        self.assertEqual((edge["consumer"], edge["provider"]), ("ledger", "billing"))
        self.assertIn("sales", edge["target"])
        self.assertNotIn("unrelated", edge["target"])

    def test_namespace_and_project(self):
        self.put("billing/Billing.csproj", """<Project><ItemGroup>
<ProjectReference Include="../payments/Pay.csproj" />
<ProjectReference Include="$(Missing)/Lib.csproj" />
</ItemGroup></Project>""")
        self.put("payments/Pay.csproj", "<Project/>")
        self.put("billing/Orders.cs", "using Pilot.Payments; namespace Shop; class Orders {}")
        self.put("payments/Pay.cs", "namespace Pilot.Payments { public class Pay {} }")
        self.put("billing/obj/Generated.cs", "invalid !")
        graph = erosion.inspect([scan_csharp(self.root)], POLICY)
        self.assertEqual({(e["kind"], e["provider"]) for e in graph["edges"]},
                         {("project", "payments"), ("import", "payments")})
        self.assertEqual(graph["unresolvedReferences"][0]["kind"], "project")
        self.put("ledger/Other.cs", "namespace Pilot.Payments; class Other {}")
        self.assertEqual(len(erosion.inspect([scan_csharp(self.root)], POLICY)["edges"]), 1)

    def test_invalid_inputs(self):
        self.put("billing/Bad.cs", "class X { !")
        unparsed, = scan_csharp(self.root)["unparsed"]  # skipped and reported, the rest is scanned
        self.assertEqual((Path(unparsed["file"]).name, unparsed["line"], unparsed["service"]), ("Bad.cs", 1, "billing"))
        self.put("billing/Bad.cs", "class X {}")
        self.put("billing/Bad.csproj", "<Project>")
        with self.assertRaisesRegex(ValueError, "Bad.csproj"):
            scan_csharp(self.root)
        with self.assertRaises(ValueError):
            scan_csharp(self.root / "missing")

    def test_shared_message_type_and_request_object(self):
        self.put("shared/Events.cs", "namespace Common { public record Done(string Currency); }")
        self.put("billing/Producer.cs", """using System.Net.Http;
using MassTransit;
using Common;
namespace Billing;
class Producer(IPublishEndpoint bus, HttpClient client) {
    async Task Post() {
        var request = new HttpRequestMessage(HttpMethod.Get, "https://ledger.test/work?token=hidden");
        await client.SendAsync(request);
        await bus.Publish<Done>(new { Currency = "EUR" });
    }
}""")
        self.put("invoice/Consumer.cs", """using MassTransit;
using Common;
namespace Invoice;
class Consumer : IConsumer<Done> {
    public Task Consume(ConsumeContext<Done> c) => Save(c.Message.Currency);
}""")
        scan = scan_csharp(self.root)
        self.assertNotIn("hidden", json.dumps(scan))
        self.assertEqual(scan["subscriptions"][0]["topic"], "masstransit:Common.Done")
        self.assertEqual(scan["publications"][0]["topic"], "masstransit:Common.Done")
        self.assertEqual([r["target"] for r in scan["references"] if r["kind"] == "http"], ["ledger.test"])

    @unittest.skipUnless(compiler(), "JDK required for five languages")
    def test_five_language_impact(self):
        topic = "urn:archguard:PaymentCompleted:v1"
        scans = scan_services(EXAMPLES / "five-language/ts", EXAMPLES / "producers", topic, ["currency"],
                              python_root=EXAMPLES / "trilingual/python", java_root=EXAMPLES / "four-language/java",
                              csharp_root=EXAMPLES / "five-language/csharp")
        pubs = [item for scan in scans for item in scan["publications"]]
        subs = [item for scan in scans for item in scan["subscriptions"]]
        finding = dict(contract=topic, producers=[p for p in pubs if p["topic"] == topic],
                       consumers=[h for scan in scans for h in scan["hits"] if h["topic"] == topic])
        impact = analyze_impact(finding, event_graph(pubs, subs))
        self.assertEqual(impact["degree"], {"invoice": 1, "ledger": 2, "notifications": 3,
                                            "billing": 4, "refunds": 5, "reporting": 5})
        graph = erosion.inspect(scans, POLICY)
        self.assertEqual((graph["dependencies"], graph["noncompliant"], graph["score"]), (13, 10, 23.08))
        self.assertEqual({r["path"] for r in graph["endpoints"]}, {"/notifications/status", "/api/billing/status"})
