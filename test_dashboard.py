import json
from html import escape as escape_html
import shutil
from pathlib import Path
import subprocess
import tempfile
import unittest
from itertools import permutations

import erosion
import local_browser

from dashboard import build


class DashboardTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.output = self.folder / "Dashboard.html"

    def report(self, name, **values):
        path = self.folder / name
        path.write_text(json.dumps({"version": 1, "result": "PASSED",
                                    "findings": [], **values}), encoding="utf-8")
        return path

    def test_standalone_and_escaped(self):
        attack = "</script><script>alert(1)</script>"
        build([self.report("check.json", head=attack)], self.output)
        page = self.output.read_text(encoding="utf-8")
        self.assertNotIn(attack, page)
        self.assertEqual(page.count("</script>"), 2)
        self.assertNotIn("%%REPORTS%%", page)
        self.assertNotIn("/*SCRIPT*/", page)
        self.assertIn("default-src 'none'", page)
        data = json.loads(page.split('id="data">')[1].split("</script>")[0])
        self.assertEqual(data[0]["data"]["head"], attack)

    def test_bad_report_preserves_previous_output(self):
        self.output.write_text("previous", encoding="utf-8")
        with self.assertRaises(ValueError):
            build([self.report("bad.json", version=2)], self.output)
        self.assertEqual(self.output.read_text(encoding="utf-8"), "previous")

    def test_refuse_json_output(self):
        source = self.report("report.json")
        with self.assertRaises(ValueError):
            build([source], source)

    def test_reject_invalid_snapshots_and_duplicates(self):
        self.output.write_text("original", encoding="utf-8")
        valid = dict(score=100, noncompliant=0, dependencies=1, violations=[],
                     edges=[dict(consumer="a", provider="b")])
        for changes in [dict(score=90), dict(edges=[]), dict(edges=[{}]),
                        dict(noncompliant=-1), dict(violations=[{}])]:
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                build([self.report("invalid.json", architecture={"after": valid | changes})], self.output)
        duplicate = self.folder / "duplicate.json"
        duplicate.write_text('{"version":2,"version":1,"result":"PASSED","findings":[]}', encoding="utf-8")
        with self.assertRaises(ValueError):
            build([duplicate], self.output)
        self.assertEqual(self.output.read_text(encoding="utf-8"), "original")

    def test_simulation_matches_engine(self):
        root = Path(__file__).parent
        policy = json.loads((root / "examples/architecture.json").read_bytes())
        pairs = list(permutations(["billing", "notifications", "payments"], 2))
        cases = []
        for mask in range(1 << len(pairs)):
            refs = [dict(service=a, provider=b, kind="import", target=b, file="app.ts", line=1)
                    for i, (a, b) in enumerate(pairs) if mask & (1 << i)]
            snapshot = erosion.inspect([dict(publications=[], subscriptions=[], references=refs)], policy)
            expected = [[v["consumer"], v["provider"], v["rule"], v["path"]]
                        for v in snapshot["violations"]]
            cases.append([snapshot["edges"], [snapshot["score"], snapshot["noncompliant"], expected]])
        script = (root / "simulation.js").read_text(encoding="utf-8-sig") + """
const [policy,cases]=JSON.parse(require("fs").readFileSync(0,"utf8"));
for(const [edges,expected] of cases){
 const result=inspectScenario(edges,policy);
 const rules=[...result.violations].map(([key,v])=>[...JSON.parse(key).slice(0,2),v.rule,v.path]);
 require("node:assert/strict").deepEqual([result.score,result.bad,rules],expected);
}
"""
        runner = self.folder / "compare.cjs"
        runner.write_text(script, encoding="utf8")
        subprocess.run([shutil.which("node") or "node", str(runner)], input=json.dumps([policy, cases]),
                       text=True, encoding="utf-8", check=True, timeout=20)

    @unittest.skipUnless(local_browser.path(), "Optional local Chromium smoke test: " + local_browser.find()[1])
    def test_browser(self):
        example = self.report("payment.json", result="FAILED",
            findings=[dict(field="currency", rule="ADR-017", change="removed",
                           impact=dict(direct=["billing"], potential={"ledger": ["billing", "ledger"]},
                                       edges=[dict(publisher=dict(service="payments", topic="payment"),
                                                   subscriber=dict(service="billing"))]),
                           contract="payment", repair=dict(field="currency", type="string", restore=True))],
            architecture=dict(after=dict(score=100, violations=[], dependencies=1, noncompliant=0,
                edges=[dict(consumer="billing", provider="payments", kind="event",
                            target="payment", rules=[], evidence=[])])),
            alerts=dict(teams=[dict(team="Billing", priority=100, risk="P1",
                services=[dict(service="billing", score=100, evidence=["invoice.ts"])])]))
        drift = self.report("pr.json", architecture=dict(
            before=dict(score=100, dependencies=1, noncompliant=0, violations=[]),
            after=dict(score=28.57, violations=[], dependencies=7, noncompliant=5),
            introduced=[], resolved=[], existing=0))
        examples = Path(__file__).parent / "examples"
        policy = json.loads((examples / "architecture.json").read_bytes())
        references = [
            dict(kind=kind, service=source, provider=target, file="api.ts", line=i,
                 target=target + ".test" if kind == "http" else target)
            for i, (source, target, kind) in enumerate([
                ("billing", "ledger", "http"), ("ledger", "billing", "http"),
                ("ledger", "payments", "import"), ("billing", "payments", "import"),
                ("reporting", "billing", "import")], 1)]
        snapshot = erosion.inspect([dict(publications=[], subscriptions=[], references=references)], policy)
        mixed = self.report("mixed.json", result="FAILED", architecture=dict(after=snapshot))
        import remediation
        remediation.run(examples / "remediation", examples / "architecture.json", self.folder / "patches")
        build([example, drift, mixed, self.folder / "patches/remediation.json"], self.output, architecture=examples / "architecture.json",
              catalog=examples / "services.json")
        smoke = """
<script>
(async()=>{
 function check(ok,label){if(!ok) throw Error(label)}
 function click(selector){document.querySelector(selector).click()}
 function select(i){$("#reports").value=i;$("#reports").onchange({target:$("#reports")})}
 function input(selector,value){
   $(selector).value=value;$(selector).dispatchEvent(new Event("input",{bubbles:true}));
 }
 if(window!==parent){
   check(innerWidth===390,"viewport "+innerWidth);
   select(2);
   for(let i=0;i<titles.length;i++){
     const nav=$("nav").children[i];
     nav.focus();nav.click();
     check(document.activeElement.getAttribute("aria-current")==="page","focus "+i);
     check(document.documentElement.scrollWidth<=innerWidth+1,"overflow "+i+" "+document.documentElement.scrollWidth);
     if(i===1){
       const node=[...document.querySelectorAll(".node")].at(-1);
       node.focus();
       check(node.getBoundingClientRect().height>=44,"node size");
     }
   }
   select(3);click('[data-page="5"]');
   check($("#patches")&&document.documentElement.scrollWidth<=innerWidth+1,"patch mobile layout");
   parent.document.body.textContent="ARCHGUARD_UI_OK";return;
 }
 if(location.hash==="#restore"){
   click('[data-page="7"]');
   check(archive.length===1,"persisted");
   click("[data-open]");check(current.name==="clean.json","reopened");
   click('[data-page="7"]');window.confirm=()=>true;click("[data-remove]");
   check(readArchive().length===0,"removed");
   document.body.textContent="ARCHGUARD_UI_OK";return;
 }
 check(document.querySelectorAll(".node").length===2,"graph");
 const languages=serviceLanguages([{evidence:[
   {publisher:{file:"send.go",service:"payments"},subscriber:{file:"consumer.py",service:"invoice"}},
   {caller:{file:"listener.ts",service:"reporting"}},
   {caller:{file:"Api.cs",service:"orders"}},{caller:{file:"Api.csproj",service:"orders"}},
   {caller:{file:"audit/src/lib.rs",service:"audit"}},{caller:{file:"archive/Cargo.toml",service:"archive"}}]}],[],[]);
 check([...languages.values()].join(",")==="Go,Python,TypeScript,C#,Rust,Rust","language labels");
 const javaData={version:1,result:"PASSED",findings:[],architecture:{after:{
  dependencies:0,noncompliant:0,score:null,violations:[],edges:[],
  endpoints:[{service:"billing",file:"App.java",line:6,method:"GET",path:"/ready"}]}}};
 reports.push({name:"java.json",data:javaData});
 activate(reports.length-1);click('[data-page="1"]');input("#kind","REST");
 check($(".node").textContent.includes("Java")&&$("#matches").textContent.includes("/ready"),"Spring endpoint");
 const csharpData={version:1,result:"PASSED",findings:[],architecture:{after:{
   dependencies:1,noncompliant:0,score:100,violations:[],edges:[{consumer:"billing",provider:"refunds",
   kind:"project",rules:[],target:"refunds/Refunds.csproj",evidence:[{caller:{service:"billing",file:"Billing.csproj",line:5}}]}],
   endpoints:[{service:"billing",file:"Bill.cs",line:7,method:"GET",path:"/api/billing/status"}]}}};
 activate(reports.push({name:"dotnet.json",data:csharpData})-1);
 click('[data-page="1"]');input("#kind","project");
 check($("#kind").value==="project"&&$("#matches").textContent.includes("Refunds.csproj"),"project references");
 input("#kind","REST");
 check($(".node").textContent.includes("C#")&&$("#matches").textContent.includes("/api/billing/status"),"ASP.NET route");
 const rustData={version:1,result:"PASSED",findings:[],architecture:{after:{
   dependencies:1,noncompliant:0,score:100,violations:[],edges:[{consumer:"audit",provider:"archive",
   kind:"cargo",rules:[],target:"archive/Cargo.toml",evidence:[{caller:{service:"audit",file:"audit/Cargo.toml",line:7}}]}],
   endpoints:[{service:"audit",file:"lib.rs",line:8,method:"GET",path:"/audit"}]}}};
 activate(reports.push({name:"rust.json",data:rustData})-1);
 click('[data-page="1"]');input("#kind","cargo");
 check($("#kind").value==="cargo"&&$("#matches").textContent.includes("archive/Cargo.toml"),"Cargo evidence");
 input("#kind","REST");
 check($(".node").textContent.includes("Rust")&&$("#matches").textContent.includes("/audit"),"Rust route");
 const apiData={version:1,result:"FAILED",findings:[{protocol:"grpc",contract:"Pay/Get",field:"Pay/Get",
   rule:"API",change:"removed RPC",producers:[{service:"payments"}],consumers:[{service:"invoice"}],
   impact:{direct:["invoice"],edges:[{publisher:{service:"payments",topic:"Pay/Get"},subscriber:{service:"invoice"}}]}}],
   architecture:{after:{dependencies:3,noncompliant:0,score:100,violations:[],
   edges:["rest","grpc","graphql"].map(kind=>({kind,consumer:"invoice",provider:"payments",rules:[],
     target:kind+"-target",evidence:[{caller:{service:"invoice",file:"read.py",line:8}}]})),
   endpoints:[{service:"payments",file:"openapi.yaml",line:5,method:"GET",path:"/items/{id}"}]}}};
 activate(reports.push({name:"api.json",data:apiData})-1);
 click('[data-page="1"]');
 for(const kind of ["rest","grpc","graphql"]){
   input("#kind",kind);
   check($("#matches").textContent.includes(kind+"-target")&&!$("#matches").textContent.includes("/items/"),kind);
 }
 input("#kind","REST");
 check($("#matches").textContent.includes("/items/")&&!$("#matches").textContent.includes("-target"),"API routes");
 click('[data-page="6"]');check($(".route").textContent.includes("payments"),"API impact");
 const wsData={...apiData,workspace:{repositories:["checkout","accounting","other"].map(id=>({id,ancestor:"deadbeef",head:"abcd1234"})),
   services:{payments:{repository:"checkout",team:"Finance"},invoice:{repository:"accounting",team:"Billing"}},
   cache:{hits:2,misses:1,reused:3},crossRepositoryEdges:3}};
 activate(reports.push({name:"workspace.json",data:wsData})-1);
 check($("main").textContent.includes("3 Git deposu")&&$("main").textContent.includes("deadbeef"),"repository overview");
 click('[data-page="1"]');input("#repository","other");
 check(!$(".node"),"repository filter");
 input("#repository","checkout");input("#owner","Finance");
 check($("#matches").textContent.includes("grpc-target"),"repository and team filter");
 click("#reset");check($("#repository").value==="","repository reset");
 const release=(label,edges)=>({label,edges,commits:{checkout:label},services:wsData.workspace.services,
   health:{score:edges.length?100:null,services:2,owned:2,dependencies:edges.length,noncompliant:0,
    cyclicServices:0,unresolvedTopics:0,unresolvedReferences:0},
   ranking:["payments","invoice"].map((service,i)=>({service,direct:+(!i&&!!edges.length),
      reachable:+(!i&&!!edges.length),critical:0,teams:0}))});
 const twinData={...wsData,twin:{versions:[release("First",[]),release("Next",apiData.architecture.after.edges)]}};
 activate(reports.push({name:"twin.json",data:twinData})-1);
 const savedTwin=JSON.stringify(current.data);
 click('[data-page="11"]');
 check($("#twinDelta").textContent.includes("Eklenen bağlantılar (3)")&&$("#twinOutcome").textContent.includes("1 doğrudan"),"twin comparison");
 change("#twinOperation","0");
 check($("#twinOutcome").textContent.includes("1 bağlantı"),"selective failure");
 click('[data-version="0"]');
 check($("#twinOutcome").textContent.includes("0 doğrudan"),"historical simulation");
 click('[data-version="1"]');click('[data-rank="1"]');
 check($("#twinService").value==="invoice"&&JSON.stringify(current.data)===savedTwin,"immutable twin");
 const invalidTwin=structuredClone(twinData);
 invalidTwin.twin.versions[0].health.owned=-1;
 let rejected=false;
 try{model(invalidTwin);}catch{rejected=true;}
 check(rejected,"invalid twin");
 select(0);
 click(".node");check($("dialog").open,"node");click("#close");
 click(".team");check($("#body").textContent.includes("invoice.ts"),"team");click("#close");
 click('[data-page="1"]');input("#service","BILL");
 check($(".matched").textContent.includes("billing"),"filter");
 input("#owner","Billing");input("#kind","event");check($(".node"),"combined");
 click("#violations");check(!$(".node"),"violations");
 click("#reset");check($(".node")&&!$(".matched"),"reset");
 const scale=$("#scale").textContent;
 click("#plus");check($("#scale").textContent!==scale,"zoom");
 const transform=$(".map").style.transform;
 $(".canvas").dispatchEvent(new KeyboardEvent("keydown",{key:"ArrowLeft"}));
 check($(".map").style.transform!==transform,"pan");
 const moved=$(".map").style.transform;
 for(const [type,x] of [["pointerdown",10],["pointermove",45],["pointerup",45]]){
   $(".canvas").dispatchEvent(new PointerEvent(type,{clientX:x,pointerId:2}));
 }
 check($(".map").style.transform!==moved,"drag");
 click("#fit");check(parseInt($("#scale").textContent)<=parseInt(scale),"fit");
 click("#heat");check($('.heat [title="billing"] .badge').textContent==="1"&&
   $('.heat [title="payments"] .badge').textContent==="0","risk");
 click('[title="payments"]');
 check($(".direct").title==="billing"&&$("#side").textContent.includes("payments")&&$(".lit"),"impact");
 click("#clear");check(!$(".direct")&&!$(".lit"),"clear");
 click("#expand");check($(".expanded"),"expand");
 click("#expand");check(!$(".expanded"),"exit");
 const cycle=downstreamDistances("x",[
   {provider:"x",consumer:"y"},{provider:"y",consumer:"z"},
   {provider:"z",consumer:"x"},{provider:"q",consumer:"x"}]);
 check(cycle.size===3&&cycle.get("z")===2&&cycle.get("x")===0,"cycle");
 m.edges.push({consumer:"ledger",provider:"billing",kind:"http"});
 m.nodes.push("ledger");
 input("#kind","event");
 click('[title="payments"]');
 check(!$('.node[title="ledger"]')&&$("#side").textContent.includes("1 servis filtre dışında"),"hidden impact");
 m.edges.pop();m.nodes.pop();
 const original=JSON.stringify(current.data);
 click('[data-page="8"]');
 function change(selector,value){
   $(selector).value=value;$(selector).dispatchEvent(new Event("change",{bubbles:true}));
 }
 change("#source","payments");
 check($("#outcome").textContent.includes("100 → Ölçülemez")&&
   $("#outcome").textContent.includes("billing → payments"),"simulate removal");
 change("#operation","add");change("#provider","billing");
 check($("#outcome").textContent.includes("100 → 0")&&
   $("#outcome").textContent.includes("Döngü")&&
   $("#outcome").textContent.includes("Katman ihlali"),"simulate cycle");
 const savedPolicy=current.policy;
 delete current.policy;show(8);change("#operation","add");
 check($("#outcome").textContent.includes("100 → ?"),"missing policy");
 current.policy=savedPolicy;
 change("#protocol","event");check($("#outcome").textContent.includes("zaten var"),"duplicate");
 click("#restart");
 check(JSON.stringify(current.data)===original,"simulation changed report");
 click('[data-page="9"]');
 check($("main").textContent.includes("required")&&!$(".advice"),"contract advice");
 select(2);
 const immutable=JSON.stringify([current.data,current.policy]);
 click('[data-page="9"]');
 const plan=recommendationPlan(m,current.policy);
 check(plan.before.score===40&&plan.items.length===3&&$(".advice h2").textContent.includes("billing → ledger"),"rank");
 check(plan.items[0].options.length===2&&plan.items[0].options[0].score===80,"alternatives");
 check(plan.items[1].options.length===1,"invalid reverse layer");
 const synthetic={...m,teams:[{services:[{service:"ledger",score:100},{service:"billing",score:10}]}]};
 check(recommendationPlan(synthetic,current.policy).items[0].edge.consumer==="billing","gain before priority");
 const isolated={layers:{a:"one",b:"two",c:"three",d:"four"},
   allows:{one:["one"],two:["two"],three:["three"],four:["four"]},forbidden:[]};
 const equalEdges=[["a","b"],["c","d"]].map(([consumer,provider])=>
   ({consumer,provider,kind:"import",target:provider,rules:["layer"]}));
 const tied={after:{dependencies:2,noncompliant:2,score:0,violations:[{},{}]},edges:equalEdges,
   nodes:["a","b","c","d"],teams:[{services:[{service:"a",score:30},{service:"c",score:90}]}]};
 check(recommendationPlan(tied,isolated).items[0].edge.consumer==="c","risk tiebreak");
 check($(".cause").textContent.includes("billing → ledger → billing"),"cycle witness");
 click('[data-pick="0"]');
 check($("#selection").textContent.includes("40 → 80"),"first score");
 change('[data-option="0"]',"1");
 check($(".proposal").textContent.includes("abone"),"event alternative");
 change('[data-option="0"]',"0");
 click('[data-pick="1"]');
 check($("#selection").textContent.includes("40 → 80"),"overlap");
 click('[data-pick="2"]');
 check($("#selection").textContent.includes("40 → 100"),"combined");
 click("#unpick");
 check(!document.querySelector("[data-pick]:checked"),"clear recommendations");
 check(!recommendationPlan(m,null).items.length,"missing rules");
 check(!recommendationPlan(m,{...current.policy,forbidden:[["billing","payments"]]}).items.length,"policy mismatch");
 check(JSON.stringify([current.data,current.policy])===immutable,"recommendation mutation");
 select(0);
 click('[data-page="6"]');
 check(document.querySelectorAll(".route").length===2&&$(".source").textContent.includes("payments"),"routes");
 click(".target");check($("#title").textContent==="billing","route detail");click("#close");
 click('[data-page="2"]');click(".issue");
 check($("#body").textContent.includes("required"),"proposal");
 click("[data-vote]");check(!$("#save").disabled,"vote");
 let exported;
 HTMLAnchorElement.prototype.click=function(){exported=this.download};
 click("#save");check(exported==="archguard-review.json","export");
 select(3);click('[data-page="5"]');
 const preview=current.data.remediation.candidates[0];
 // A CRLF checkout (Git autocrlf on Windows) yields a CRLF patch: the preview shows its lines once,
 // the downloaded file below keeps the exact bytes.
 check($(".patch-code").textContent===preview.patch.replace(/\\r/g,"")&&$("#patches").textContent.includes("100"),
       "patch preview");
 click("[data-patch]");check(exported===preview.filename,"patch download");
 check($("#patches").textContent.includes(preview.approval)&&$("#save").disabled,"approval separate from review");
 const batch=structuredClone(current.data);
 const migration=batch.remediation.candidates[0];
 const moves=["typescript","go","java","python","rust","csharp"].map(language=>({
   language,consumer:"invoice",file:language+"/invoice/example",line:2,original:"old",replacement:"new"}));
 Object.assign(migration,{moves,files:moves.map(row=>row.file),risk:"high",reasons:["Multiple languages"]});
 activate(reports.push({name:"migration.json",data:batch})-1);
 click('[data-page="5"]');
 check(document.querySelectorAll(".move-row").length===6&&$("#patches").textContent.includes("Yüksek risk"),"batch risk");
 check($("#patches").textContent.includes("--rollback "+preview.approval),"rollback command");
 click("[data-patch]");check(exported===preview.filename&&$("#save").disabled,"batch export");
 select(0);
 click('[data-page="10"]');
 const brief=executiveSummary(current,m,[]);
 check(brief.services[0].service==="payments"&&brief.services[0].impacted===1,"service rank");
 check(brief.spectrum[0].count===1&&brief.contracts===1&&brief.score===100,"summary metrics");
 check(!$(".executive").textContent.includes("invoice.ts"),"raw evidence");
 const html=executiveDocument({...brief,name:"<img src=x>"});
 const doc=new DOMParser().parseFromString(html,"text/html");
 check(!doc.querySelector("script,img")&&doc.querySelector("table")&&
       !html.includes("invoice.ts")&&!html.includes("required"),"portable summary");
 click("#briefHtml");check(exported==="archguard-summary.html","summary download");
 click("#briefJson");check(exported==="archguard-summary.json","metrics download");
 const a="a".repeat(40),b="b".repeat(40),c="c".repeat(40);
 const snap=score=>({score,dependencies:4,noncompliant:4-score/25});
 const pr=(ancestor,head,x,y)=>({data:{ancestor,head,architecture:{before:snap(x),after:snap(y)}}});
 const previous=pr(a,b,100,75),now=pr(b,c,75,50);
 check(healthSeries(now,[previous,previous]).map(p=>p.score).join(",")==="100,75,50","linked history");
 check(healthSeries(now,[pr(a,b,100,25)]).length===2,"different snapshot");
 check(healthSeries(now,[previous,pr(a,b,50,75)]).length===2,"ambiguous parent");
 check(healthSeries(now,[{...previous,demo:true}]).length===2,"demo isolation");
 select(2);click('[data-page="10"]');
 check(executiveSummary(current,m,[]).services.find(s=>s.service==="billing").impacted===2,"cycle count");
 select(1);click('[data-page="10"]');
 check($(".brief").textContent.includes("71,43"),"decline");
 select(1);click('[data-page="4"]');
 check($("main").textContent.includes("28.57"),"drift");
 click('[data-page="5"]');check($("#save").disabled,"isolation");
 select(0);click(".issue");click('[data-vote]:last-child');
 check($("#save").disabled,"undo");
 const invalid={version:1,result:"PASSED",findings:[],architecture:{after:{
   dependencies:10,noncompliant:1,score:100,violations:[]}}};
 const priorCount=reports.length;
 const files=[new File(["{}"],"bad.json"),new File([JSON.stringify(invalid)],"invalid.json"),new File([JSON.stringify({
 version:1,result:"PASSED",findings:[],decision:{id:"<img src=x>"}})],"clean.json")];
 await $("#files").onchange({target:{files}});
 check(reports.length===priorCount+1&&$("#error").textContent.includes("invalid.json"),"invalid score");
 check($("#error").textContent.includes("bad.json") && !$("main img") &&
 $("main").textContent.includes("clean.json"),"import");
 click('[data-page="10"]');
 check(executiveSummary(current,m,[]).teams===null&&$(".brief").textContent.includes("sınırlı"),"missing analysis");
 click('[data-page="7"]');click("#archive");
 check($("#archive").disabled&&readArchive().length===1,"archive");
 const chain=Array.from({length:999},(_,i)=>({consumer:"s"+(i+1),provider:"s"+i,
   kind:"http",target:"s"+i,rules:[],evidence:[]}));
 const large={version:1,result:"PASSED",findings:[],architecture:{after:{
   dependencies:chain.length,noncompliant:0,score:100,violations:[],edges:chain}}};
 await $("#files").onchange({target:{files:[new File([JSON.stringify(large)],"chain.json")]}});
 check(document.querySelectorAll(".node").length===1000,"large graph");
 click('[data-page="1"]');
 check($(".node").getBoundingClientRect().height>=44,"large graph scale");
 input("#service","s999");
 check(document.querySelectorAll(".node").length===2,"large graph filter");
 click('[data-page="10"]');
 check(document.querySelectorAll(".rankwrap tbody tr").length===1000,"large table");
 document.body.textContent="ARCHGUARD_UI_OK";
})().catch(e=>parent.document.body.textContent="Error "+e.message)
</script>
"""
        html = self.output.read_text(encoding="utf8").rsplit("</html>", 1)[0] + smoke + "</html>"
        self.output.write_text(html, encoding="utf8")
        command = [local_browser.path(), "--headless=new",
            "--disable-background-networking", "--no-first-run", "--disable-extensions",
            "--disable-sync", "--disable-gpu", "--virtual-time-budget=5000",
            f"--user-data-dir={self.folder / 'profile'}", "--dump-dom"]
        for suffix in ("", "#restore", "#narrow"):
            if suffix == "#narrow":
                # Headless Chrome clamps the top-level window width on Windows.
                self.output.write_text('<!doctype html><body><iframe width="390" height="844" srcdoc="'
                                       + escape_html(html) + '"></iframe></body>', encoding="utf8")
            size = "390,844" if suffix == "#narrow" else "1366,900"
            proc = subprocess.run([*command, "--window-size="+size, self.output.as_uri()+suffix],
                                  capture_output=True, timeout=40)
            self.assertRegex(proc.stdout[-200:], rb"<body>ARCHGUARD_UI_OK\s*</body>")

    def english_build(self):
        from unittest import mock
        examples = Path(__file__).parent / "examples"
        report = self.report("payment.json", result="FAILED",
            findings=[dict(field="currency", rule="ADR-017", change="removed", contract="payment",
                           impact=dict(direct=["billing"], potential={}, edges=[]))],
            architecture=dict(after=erosion.inspect([dict(publications=[], subscriptions=[], references=[
                dict(kind=kind, service=source, provider=target, file="api.ts", line=i, target=target)
                for i, (source, target, kind) in enumerate([("billing", "ledger", "import"),
                    ("ledger", "billing", "import"), ("reporting", "billing", "import")], 1)])],
                json.loads((examples / "architecture.json").read_bytes()))),
            alerts=dict(teams=[dict(team="Faturalama", priority=100, risk="P1",
                services=[dict(service="billing", score=100, evidence=["invoice.ts"])])]))
        with mock.patch.dict("os.environ", {"ARCHGUARD_LANG": "en"}):
            build([report], self.output, architecture=examples / "architecture.json",
                  catalog=examples / "services.json")
        return self.output.read_text(encoding="utf8")

    def test_english_build_embeds_language_and_messages(self):
        html = self.english_build()
        start = html.index("const AG_I18N = ") + len("const AG_I18N = ")
        table = json.JSONDecoder().raw_decode(html[start:])[0]
        self.assertEqual(table["lang"], "en")
        self.assertEqual(table["messages"]["Genel bakış"], "Overview")
        self.assertIn('id="lang"', html)
        self.assertIn('id="theme"', html)

    @unittest.skipUnless(local_browser.path(), "Optional local Chromium smoke test: " + local_browser.find()[1])
    def test_browser_english(self):
        """Every page of an English build: no Turkish letters outside the catalog's team names."""
        html = self.english_build()
        teams = sorted({entry["team"] for entry in json.loads(
            (Path(__file__).parent / "examples/services.json").read_bytes()).values()}, key=len)[::-1]
        scan = """
<script>
(async()=>{
 const teams=%s, bad=[];
 const nav=document.querySelector("nav");
 for(let i=0;i<nav.children.length;i++){
  nav.children[i].click();
  let text=document.body.innerText;
  for(const team of teams) text=text.split(team).join("");
  for(const line of text.split("\\n")) if(/[çğıöşüÇĞİÖŞÜ]|\\b(ve|ile|bir|yok|var|indir|ekran|Kritik|Kritiklik|Standart|Potansiyel|Sahiplik|giderilen|devam|eden|servis|takım|Yeni|Geri|Reddet|Onayla|Bekliyor|belirtilmedi)\\b/.test(line)) bad.push(i+": "+line);
 }
 if(document.documentElement.lang!=="en") bad.push("lang="+document.documentElement.lang);
 document.body.textContent=bad.length?"TURKISH "+JSON.stringify(bad):"ARCHGUARD_EN_OK";
})().catch(e=>document.body.textContent="Error "+e.message)
</script>""" % json.dumps(teams, ensure_ascii=False)
        self.output.write_text(html.rsplit("</html>", 1)[0] + scan + "</html>", encoding="utf8")
        proc = subprocess.run([local_browser.path(), "--headless=new", "--disable-background-networking",
            "--no-first-run", "--disable-extensions", "--disable-sync", "--disable-gpu",
            "--virtual-time-budget=5000", f"--user-data-dir={self.folder / 'profile'}", "--dump-dom",
            "--window-size=1366,900", self.output.as_uri()], capture_output=True, timeout=40)
        self.assertRegex(proc.stdout[-300:].decode("utf8", "replace"), r"<body>ARCHGUARD_EN_OK\s*</body>",
                         proc.stdout[-2000:].decode("utf8", "replace"))


if __name__ == "__main__":
    unittest.main()
