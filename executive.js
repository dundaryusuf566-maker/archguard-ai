// Only join adjacent PRs when both the revision and its complete snapshot agree.
function healthSeries(item,available){
 const points=[],visited=new Set();
 const point=(id,a)=>({revision:typeof id==="string"?id.slice(0,10):null,
   score:a.score??null,dependencies:a.dependencies,noncompliant:a.noncompliant});
 let data=item.data;
 if(!data.architecture?.after)return points;
 points.push(point(data.head,data.architecture.after));
 visited.add(data.head);
 while(data.architecture.before){
   const prior=data.architecture.before, id=data.ancestor;
   if(id&&visited.has(id))break;
   points.unshift(point(id,prior));
   if(typeof id!=="string"||!/^([0-9a-f]{40}|[0-9a-f]{64})$/i.test(id))break;
   visited.add(id);
   const parents=available.filter(r=>!!r.demo===!!item.demo&&r.data.head===id&&
     r.data.architecture?.before&&JSON.stringify(r.data.architecture.after)===JSON.stringify(prior));
   const unique=new Map(parents.map(r=>[JSON.stringify([r.data.ancestor,r.data.architecture.before]),r.data]));
   if(unique.size!==1)break;
   data=unique.values().next().value;
 }
 return points;
}

// Reuse the adjacency list and traversal buffers across all service rankings.
function impactCounter(nodes,edges){
 const ids=new Map([...nodes].map((s,i)=>[s,i]));
 const children=Array.from({length:ids.size},()=>[]);
 for(const e of edges)children[ids.get(e.provider)].push(ids.get(e.consumer));
 const seen=new Uint32Array(ids.size),queue=new Uint32Array(ids.size);
 let visit=0;
 return service=>{
   const start=ids.get(service);
   queue[0]=start;
   seen[start]=++visit;
   let size=1;
   for(let k=0;k<size;k++){
     for(const child of children[queue[k]]){
       if(seen[child]===visit)continue;
       seen[child]=visit;
       queue[size++]=child;
     }
   }
   return size-1;
 };
}

function executiveSummary(item,report,available){
 const {after,delta,teams,edges}=report;
 const levels=new Map([["critical",3],["important",2],["standard",1]]);
 const criticality=new Map(Object.entries(item.criticality??{}));
 const owners=new Map([...Object.entries(item.teams??{}),...report.owners]);
 const risks=teams.map(t=>{
   for(const service of t.services){
     if(levels.has(service.criticality))criticality.set(service.service,service.criticality);
   }
   return {team:t.team,risk:t.risk,priority:t.priority,services:t.services.length};
 }).sort((a,b)=>b.priority-a.priority);
 const issues=serviceIssues(report);
 const complete=!!after&&Array.isArray(after.edges)&&after.dependencies===edges.length;
 const names=new Set([...report.nodes,...issues.keys()]);
 for(const team of teams)for(const s of team.services)names.add(s.service);
 const services=[];
 const count=complete?impactCounter(names,edges):null;
 for(const service of names){
   if(typeof service!=="string")continue;
   const level=criticality.get(service);
   const impacted=count?count(service):null;
   services.push({service,team:owners.get(service)??null,level:levels.has(level)?level:null,
     impacted,issues:issues.get(service)?.size??0});
 }
 services.sort((a,b)=>(levels.get(b.level)??0)-(levels.get(a.level)??0)||
   b.impacted-a.impacted||b.issues-a.issues||a.service.localeCompare(b.service,"tr"));
 const spectrum=["P1","P2","P3"].map(label=>({label,count:risks.filter(t=>t.risk===label).length}));
 const other=risks.length-spectrum.reduce((sum,b)=>sum+b.count,0);
 if(other)spectrum.push({label:T("Diğer"),count:other});
 const n=a=>Array.isArray(a)?a.length:null;
 const gaps=after?.unresolvedTopics&&after?.unresolvedReferences?
   after.unresolvedTopics.length+after.unresolvedReferences.length:null;
 return {
   name:item.name,example:!!item.demo,result:report.data.result,score:after?.score??null,
   dependencies:after?.dependencies??null,noncompliant:after?.noncompliant??null,
   violations:n(after?.violations),contracts:report.data.findings.length,
   newIssues:n(delta?.introduced),existing:delta?.existing??null,resolved:n(delta?.resolved),
   sharedDatabases:after?.databases?.filter(db=>db.services.length>1).length??null,
   gaps,unowned:services.length?services.filter(s=>s.team==null).length:null,
   history:healthSeries(item,available),services,
   teams:report.alerts?risks:null,spectrum:report.alerts?spectrum:null
 };
}

function executiveMessage(d){
 const points=d.history;
 const prior=points.at(-2)?.score;
 const delta=prior!=null&&d.score!=null?Number((d.score-prior).toFixed(2)):null;
 const lead=delta!=null&&delta!==0?
   `${T("Bağımlılık uyumu {0} puan {1}.", Math.abs(delta).toLocaleString(LOCALE), delta<0?T("düştü"):T("yükseldi"))}`:
   d.contracts?`${T("{0} sözleşme bulgusu inceleme bekliyor.", d.contracts)}`:
   d.noncompliant?`${T("{0} bağlantı mimari kurallara uymuyor.", d.noncompliant)}`:
   d.score===100?T("Ölçülen bağlantıların tamamı kurallara uyuyor."):T("Bağımlılık uyumu için karşılaştırma sınırlı.");
 const urgent=d.teams?.filter(t=>t.risk==="P1").map(t=>t.team)??[];
 const action=urgent.length?`${T("Önce P1 takımlarının bulgularını inceleyin. {0}", urgent.join(" · "))}`:
   d.contracts?T("Sözleşme değişikliklerini yayımdan önce doğrulayın."):
   d.noncompliant?T("Uyumsuz bağlantılar için önerileri inceleyin."):
   d.gaps?T("Çözümlenemeyen referansları servis kataloğuyla eşleştirin."):
   d.score==null?T("Mimari politika ve servis grafiği içeren bir rapor seçin."):T("Yeni değişikliklerde uyumu izleyin.");
 return {lead,action};
}
function executiveBody(d){
 const {lead,action}=executiveMessage(d);
 const fmt=n=>Number.isFinite(n)?n.toLocaleString(LOCALE):"—";
 const width=n=>Number.isFinite(n)?Math.max(0,Math.min(n,100)):0;
 const card=(label,value,note)=>`<article><b>${label}</b><div class="value">${fmt(value)}</div><small>${note}</small></article>`;
 const meter=(value,color)=>`<div class="track"><div style="width:${width(value)}%;background:${color}"></div></div>`;
 const trend=d.history.length<2?empty(T("Karşılaştırma için PR öncesi ve sonrası analiz gerekli.")):
   d.history.map((p,i)=>{
     const label=i===d.history.length-1?T("PR sonrası"):i===d.history.length-2?T("PR öncesi"):T("Önceki sürüm");
     return `<div class="space"><div class="bar"><b>${label} <small>${escape(p.revision??"")}</small></b><strong>${fmt(p.score)} / 100</strong></div>
       ${meter(p.score,"#6356de")}<small>${T("{0} bağlantı · {1} uyumsuz", fmt(p.dependencies), fmt(p.noncompliant))}</small></div>`;
   }).join("");
 const debt=[
   [T("Sözleşme bulguları"),d.contracts],[T("Mimari ihlaller"),d.violations],
   [T("Uyumsuz bağlantılar"),d.noncompliant],[T("Çözümlenemeyen referanslar"),d.gaps],
   [T("Ortak veritabanları"),d.sharedDatabases],[T("Takımı bilinmeyen servisler"),d.unowned]
 ].map(([label,count])=>`<div class="bar execrow"><span>${label}</span><b>${fmt(count)}</b></div>`).join("");
 const levelNames=new Map([["critical",T("Kritik")],["important",T("Önemli")],["standard",T("Standart")]]);
 const ranks=d.services.map((s,i)=>`<tr><td>${i+1}</td><td><b>${escape(s.service)}</b><small>${escape(s.team??T("Takım bilinmiyor"))}</small></td>
 <td>${tag(levelNames.get(s.level)??"Belirsiz",s.level==="critical"?"red":s.level==="important"?"amber":"")}</td>
 <td>${fmt(s.impacted)}</td><td>${fmt(s.issues)}</td></tr>`).join("");
 const teamBody=d.teams?.length?`<div class="row actions space">${d.spectrum.map(b=>tag(`${b.label} · ${b.count}`,b.label==="P1"?"red":b.label==="P2"?"amber":"")).join("")}</div>`+
   d.teams.map(t=>`<div class="space"><div class="bar"><b>${escape(t.team)}</b><span>${escape(t.risk)} · ${fmt(t.priority)} / 100</span></div>
   ${meter(t.priority,t.risk==="P1"?"#cb3955":t.risk==="P2"?"#df8b33":"#6159d4")}<small>${T("{0} servis", fmt(t.services))}</small></div>`).join(""):
   empty(d.teams?T("Bu raporda puanlanmış takım yok."):T("Takım riski için katalogla analiz gerekli."));
 return `<div class="executive">
 <section class="brief"><div class="bar"><b>${d.example?T("ÖRNEK ANALİZ"):T("YEREL ANALİZ")} · ${escape(d.name)}</b>${tag(d.result==="PASSED"?T("Kontrol geçti"):T("Kontrol başarısız"),d.result==="PASSED"?"green":"red")}</div>
 <h2>${escape(lead)}</h2><p>${escape(action)}</p></section>
 <div class="metrics">
 ${card(T("Bağımlılık uyumu"),d.score,T("100 üzerinden · ADR hariç"))}
 ${card(T("Mimari ihlaller"),d.violations,`${T("{0} uyumsuz bağlantı", fmt(d.noncompliant))}`)}
 ${card(T("Sözleşme bulguları"),d.contracts,T("Analiz kapsamındaki sözleşmeler"))}
 ${card(T("P1 takımları"),d.spectrum?.[0].count,`${T("{0} puanlanmış takım", fmt(d.teams?.length))}`)}
 </div>
 <div class="split execpair"><section><h2>${T("Mimari sağlık eğilimi")}</h2>${trend}
 ${d.newIssues==null?"":`<div class="row actions space">${tag(`${T("{0} yeni", fmt(d.newIssues))}`,"red")}${tag(T("{0} devam eden", fmt(d.existing)))}${tag(T("{0} giderilen", fmt(d.resolved)),"green")}</div><small>${T("Son PR’daki mimari ihlaller")}</small>`}</section>
 <section><h2>${T("Teknik borç göstergeleri")}</h2>${debt}<small>${T("Bir bağlantı birden fazla ihlal içerebilir. Sayılar toplanmaz.")}</small></section></div>
 <div class="split"><section><h2>${T("Kritik servis sıralaması")}</h2>
 <p class="space">${T("Önce katalogdaki kritiklik, ardından bağımlı servis sayısı ve bulgu sayısı kullanılır.")}</p>
 ${ranks?`<div class="rankwrap"><table><thead><tr><th>#</th><th>${T("Servis ve takım")}</th><th>${T("Kritiklik")}</th><th>${T("Bağımlı")}</th><th>${T("Bulgu")}</th></tr></thead><tbody>${ranks}</tbody></table></div>`:empty(T("Servis verisi yok."))}
 <small>${T("Bağımlılar doğrudan ve dolaylı servisleri birer kez içerir. Aynı bulgu birden fazla servise bağlanabilir.")}</small></section>
 <section><h2>${T("Takım risk dağılımı")}</h2>${teamBody}<small>${T("Öncelik puanı analizin önerdiği inceleme sırasını gösterir.")}</small></section></div>
 <p class="space">${T("— işareti veri bulunmadığını gösterir. Statik analiz çalışma zamanı garantisi vermez.")}</p></div>`;
}

function executiveDocument(d){
 const css=$("style").textContent;
 return `<!doctype html><html lang="${LANG}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
 <meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
 <title>${T("ArchGuard AI · Yönetici özeti")}</title><style>${css}</style></head><body><main>
 <h1>${T("ArchGuard AI · Yönetici özeti")}</h1>${executiveBody(d)}</main></body></html>`;
}
function executiveView(){
 return `<div class="bar space"><small>${T("İndirilen özet servis ve takım adlarını içerir. Yazdır menüsünden PDF olarak kaydedebilirsiniz.")}</small>
 <div class="row actions"><button id="briefJson">${T("JSON indir")}</button><button class="primary" id="briefHtml">${T("Yönetici raporunu indir")}</button></div></div><div id="summaryView"></div>`;
}
function mountExecutive(){
 const summary=executiveSummary(current,m,[...reports,...(readArchive()??[])]);
 $("#summaryView").innerHTML=executiveBody(summary);
 $("#briefJson").onclick=()=>download(summary,"archguard-summary.json");
 $("#briefHtml").onclick=()=>download(new Blob([executiveDocument(summary)],{type:"text/html;charset=utf-8"}),"archguard-summary.html");
}
