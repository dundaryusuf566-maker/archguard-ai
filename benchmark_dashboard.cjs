"use strict";
// Local, deterministic fixture. Measurements exclude file loading and DOM rendering.
const fs=require("node:fs"),path=require("node:path"),assert=require("node:assert/strict");
const sources=["simulation","explorer","executive","recommendations"]
 .map(name=>fs.readFileSync(path.join(__dirname,name+".js"),"utf8")).join("\n");
const {inspectScenario,executiveSummary,recommendationPlan}=new Function(sources+
 "\nreturn {inspectScenario,executiveSummary,recommendationPlan}")();
function measure(run){
 const samples=[];
 for(let k=0;k<4;k++){
   const start=performance.now();
   run();
   if(k)samples.push(performance.now()-start);
 }
 return +samples.sort((a,b)=>a-b)[1].toFixed(2);
}
function fixture(count){
 const nodes=Array.from({length:count},(_,i)=>"service-"+i);
 const edges=nodes.slice(1).map((consumer,i)=>({consumer,provider:nodes[i],kind:"http",target:nodes[i],rules:[]}));
 const after={dependencies:edges.length,edges,violations:[],noncompliant:0,score:100};
 const data={findings:[],architecture:{after}};
 return {report:{after,edges,nodes,data,teams:[],owners:new Map()},item:{name:"chain",data},
   policy:{layers:Object.fromEntries(nodes.map(n=>[n,"app"])),allows:{app:["app"]},forbidden:[]}};
}
for(const n of [250,1000]){
 const {report,item,policy}=fixture(n);
 const simulation=measure(()=>assert.equal(inspectScenario(report.edges,policy).score,100));
 const summary=measure(()=>{
   const {services}=executiveSummary(item,report,[]);
   assert.equal(services.length,n);
   assert.equal(services[0].impacted,n-1);
   assert.equal(services.at(-1).impacted,0);
 });
 console.log(JSON.stringify({nodes:n,simulation,summary}));
}
const {report,policy}=fixture(120);
for(const edge of report.edges.slice(0,12)){
 edge.rules=["forbidden"];
 policy.forbidden.push([edge.consumer,edge.provider]);
}
report.after.noncompliant=12;
report.after.score=89.92;
console.log(JSON.stringify({nodes:120,advice:measure(()=>assert.equal(recommendationPlan(report,policy).items.length,12))}));
// Independent cycles linked by an acyclic chain.
const ring=fixture(1000);
for(let i=0;i<1000;i+=10){
 ring.report.edges.push({consumer:ring.report.nodes[i],provider:ring.report.nodes[i+9],
   kind:"event",target:"feedback-"+i,rules:[]});
}
const cycles=measure(()=>{
 const snapshot=inspectScenario(ring.report.edges,ring.policy);
 assert.equal(snapshot.bad,1000);
 assert.equal(snapshot.violations.size,1000);
});
console.log(JSON.stringify({nodes:1000,edges:ring.report.edges.length,cycleSimulation:cycles}));
