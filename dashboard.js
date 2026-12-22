"use strict";
const DECISIONS = [N("Onaylandı"), N("Reddedildi")], PENDING = N("Bekliyor"); // stored and downloaded in Turkish; shown with T()
const $ = s => document.querySelector(s);
const escape = value => String(value ?? "—").replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`);
const tag = (text,color="") => `<span class="tag ${color}">${escape(text)}</span>`;
const empty = text => `<p class="space">${escape(text)}</p>`;
const evidence = data => `<pre>${escape(JSON.stringify(data,null,2))}</pre>`;
const titles = [T("Genel bakış"),T("Bağımlılıklar"),T("Risk ve ihlaller"),T("Takım etkisi"),T("Erozyon"),T("Düzeltmeler"),T("Etki yolları"),T("Geçmiş"),T("Simülasyon"),T("Öneriler"),T("Yönetici özeti"),T("Dijital ikiz")];
const paths = [
 "M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z",
 "M9 3h6v6H9zM2 16h6v6H2zM16 16h6v6h-6zM12 9v4M5 16v-3h14v3",
 "M12 3 1 21h22ZM12 10v4m0 3v1",
 "M15 21v-2q0-5-7-5t-7 5v2M12 7a4 4 0 1 1-8 0 4 4 0 1 1 8 0M16 4q7 4 0 7m1 4q6 0 6 6",
 "M3 4v17h18M6 8l5 5 4-3 6 7",
 "M12 2 3 5v6q0 7 9 11 9-4 9-11V5ZM8 11l3 3 5-5",
 "M2 6h18l-4-4m4 4-4 4M22 18H4l4 4m-4-4 4-4",
 "M3 12a9 9 0 1 0 2-6L2 9m0-6v6h6m4-2v6l4 2",
 "M8 3h8M10 3v7L3 21h18l-7-11V3M7 15h10",
 "M9 18h6m-5 4h4M9 15C9 12 5 12 5 8a7 7 0 1 1 14 0c0 4-4 4-4 7Z",
 "M3 3v18h18M7 17v-5m6 5V6m6 11V9",
 "M12 2 2 7v10l10 5 10-5V7L12 2M2 7l10 5 10-5M12 12v10"
];
const icon = i => `<svg width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round" stroke-linecap="round" aria-hidden="true"><path d="${paths[i]}"/></svg>`;
const labels = new Map([["cycle",T("Döngü")],["layer",T("Katman ihlali")],["forbidden",T("Yasak bağlantı")],["unmapped",T("Tanımsız servis")]]);
const fixes = new Map([
 ["cycle",T("Döngüdeki geri çağrıyı ayırın. Ortak davranışı bağımsız bir bileşene taşıyıp grafiği yeniden analiz edin.")],
 ["layer",T("Çağrıyı izin verilen katmanın arayüzü üzerinden yönlendirin.")],
 ["forbidden",T("Yasak bağımlılığı kaldırıp izin verilen servis arayüzünü kullanın.")],
 ["unmapped",T("Servisin katman eşlemesini mimari politikaya ekleyin.")]
]);
function serviceLanguages(edges,databases,findings,endpoints=[]){
 const result=new Map(),names=new Map([["py","Python"],["ts","TypeScript"],["go","Go"],["java","Java"],["kt","Kotlin"],["kts","Kotlin"],["cs","C#"],["csproj","C#"],["rs","Rust"],["js","JavaScript"],["cjs","JavaScript"],["mjs","JavaScript"],["tsx","TypeScript"]]);
 function note(site){
   if(typeof site?.file!=="string"||typeof site.service!=="string")return;
   const language=/(^|[\\/])Cargo\.toml$/.test(site.file)?"Rust":names.get(site.file.split(".").pop().toLowerCase());
   if(!language)return;
   if(!result.has(site.service))result.set(site.service,new Set());
   result.get(site.service).add(language);
 }
 endpoints.forEach(note);
 for(const row of [...edges,...databases]){
   if(!Array.isArray(row.evidence))continue;
   for(const item of row.evidence){
     note(item);note(item?.publisher);note(item?.subscriber);note(item?.caller);
   }
 }
 for(const f of findings){
   for(const sites of [f.producers,f.consumers])if(Array.isArray(sites))sites.forEach(note);
 }
 return new Map([...result].map(([s,set])=>[s,[...set].sort().join(" / ")]));
}
function model(data){
 if(data?.version!==1 || !["PASSED","FAILED"].includes(data.result) || !Array.isArray(data.findings))
   throw Error(T("ArchGuard v1 raporu bekleniyor."));
 const delta=data.architecture, after=delta?.after, alerts=data.alerts;
 const teams=alerts?.teams ?? [], owners=new Map(), nodes=new Set();
 const array=a=>{if(!Array.isArray(a))throw Error(T("Liste bekleniyor."));};
 const record=x=>x&&typeof x==="object"&&!Array.isArray(x);
 const name=x=>typeof x==="string"&&x.trim();
 if(data.findings.some(f=>!record(f)))throw Error(T("Geçersiz bulgu."));
 if(delta!==undefined){
   if(!record(delta)||!record(after))throw Error(T("Mimari özet eksik."));
   for(const snapshot of delta.before===undefined?[after]:[delta.before,after]){
     const {dependencies:n,noncompliant:bad,score}=snapshot;
     if(!Number.isSafeInteger(n)||!Number.isSafeInteger(bad)||bad<0||bad>n||
        (score??null)!==complianceScore(n,bad))throw Error(T("Uyum puanı veya bağlantı sayısı tutarsız."));
     array(snapshot.violations);
     for(const v of snapshot.violations)array(v.path);
     for(const field of ["edges","databases","endpoints","unresolvedTopics","unresolvedReferences"]){
       if(field in snapshot)array(snapshot[field]);
     }
     if(snapshot.edges&&snapshot.edges.length!==n)throw Error(T("Bağlantı listesi eksik."));
   }
   if(delta.before) for(const list of [delta.introduced,delta.resolved]){
     array(list);
     for(const v of list)array(v.path);
   }
 }
 if(alerts!==undefined&&(!record(alerts)||!Array.isArray(alerts.teams)))throw Error(T("Takım verisi eksik."));
 array(teams);
 const add=s=>{ if(!name(s)) throw Error(T("Geçersiz servis adı")); nodes.add(s); };
 if(data.workspace){
   array(data.workspace.repositories);
   if(!record(data.workspace.services))throw Error(T("Depo servisleri eksik."));
   for(const [service,info] of Object.entries(data.workspace.services)){
     add(service);
     if(name(info.team))owners.set(service,info.team);
   }
 }
 for(const s of alerts?.sources??[]) owners.set(s.service,s.team);
 for(const t of teams){
   if(!name(t.team)||!Number.isFinite(t.priority)||t.priority<0||t.priority>100)throw Error(T("Takım önceliği geçersiz."));
   array(t.services);
   for(const s of t.services){
     if(!name(s.service))throw Error(T("Servis adı eksik."));
     array(s.evidence);
     owners.set(s.service,t.team);
   }
 }
 if(data.twin!==undefined)validateTwin(data.twin);
 if(data.remediation!==undefined){
   const r=data.remediation;
   array(r.candidates);array(r.manual);
   for(const c of r.candidates){
     if(c.moves!==undefined){
       array(c.moves);array(c.files);array(c.reasons);
       if(!c.files.length||!c.moves.length||!c.files.every(name)||!c.reasons.every(name)||
          !["medium","high"].includes(c.risk)||c.moves.some(x=>!c.files.includes(x.file)||
           ![x.language,x.consumer,x.original,x.replacement].every(name)||!Number.isSafeInteger(x.line)||x.line<1))
         throw Error(T("Geçiş paketi tutarsız."));
     }else if(!name(c.file)||!Array.isArray(c.lines)||!c.lines.every(Number.isSafeInteger)){
       throw Error(T("Yama konumu eksik."));
     }
     if(!name(c.patch)||typeof c.approval!=="string"||!/^[a-f0-9]{64}$/.test(c.approval)
       ||!record(c.delta?.after)
       ||!Array.isArray(c.delta.resolved)||!Array.isArray(c.delta.introduced)
       ||c.delta.introduced.length||!Number.isFinite(c.delta.after.score)||c.delta.after.score<=after.score)
       throw Error(T("Yama önizlemesi tutarsız."));
   }
   for(const row of r.manual)array(row.cycle);
 }
 const edges=after?.edges ?? [], databases=after?.databases??[];
 for(const e of edges){
   add(e.provider);add(e.consumer);
   if(e.rules!==undefined)array(e.rules);
 }
 for(const db of databases) db.services.forEach(add);
 const issues=data.findings.map(f=>{
   if(f.protocol){
     for(const site of [...f.producers,...f.consumers])add(site.service);
   }
   const fix=f.repair;
   return {label:f.rule,title:`${f.field??f.contract} · ${changeLabel(f.change)}${f.detail?` (${f.detail})`:""}`,
     detail:f.contract, raw:f, suggestion:fix?.manual ?? (fix?.field ?
       `${T("{0}{1} alanını required listesine ekleyin.", fix.restore?`${T("{0} alanını {1} türüyle geri yükleyin.", fix.field, fix.type)} `:"", fix.field)}` :
       T("Yayımlanmış sözleşmeyle uyumluluğu elle inceleyin."))};
 });
 for(const v of after?.violations??[]){
   issues.push({label:labels.get(v.rule)??v.rule,title:v.path.join(" → "),detail:`${v.kind??"event"} · ${v.topic}`,raw:v,
     suggestion:fixes.get(v.rule)??T("Mimari politikayı gözden geçirin.")});
 }
 const endpoints=after?.endpoints??[];
 for(const route of endpoints){
   if(!name(route.method)||!name(route.path))throw Error(T("Geçersiz REST rotası"));
   add(route.service);
 }
 const languages=serviceLanguages(edges,databases,data.findings,endpoints);
 return {data,delta,after,teams,owners,alerts,issues,databases,edges,endpoints,languages,nodes:[...nodes]};
}
const reports=JSON.parse($("#data").textContent).filter(item=>{
 try{model(item.data);return true;}
 catch{$("#error").textContent+=item.name+T(" geçersiz analiz verisi içeriyor. ");return false;}
});
let current, page=0, m;
function activate(i){
 const item=reports[i];
 m=model(item.data);
 current=item;
 current.decisions??=new Map();
 $("#reports").innerHTML=reports.map((r,j)=>`<option value="${j}">${r.demo?T("Örnek · "):""}${escape(r.name)}</option>`).join("");
 $("#reports").value=i;
 show(0);
}
function metrics(){
 const boxes=[
   [5,T("Bağımlılık uyumu"),m.after?.score??"—",m.after?.score!=null?"/ 100":"",T("ADR kontrolleri hariç"),m.after?.score===100?"green":""],
   [1,T("Bağımlılıklar"),m.after?.dependencies??"—","",m.after?.edges?`${T("{0} servis · {1} ortak veritabanı", m.nodes.length, m.databases.length)}`:T("Grafik verisi yok"),""],
   [2,T("Bulgu sayısı"),m.issues.length,"",`${T("{0} sözleşme · {1} mimari", m.data.findings.length, m.after?.violations?.length??"—")}`, "red"],
   [3,T("Etkilenen takımlar"),m.alerts?m.teams.length:"—","",m.alerts?`${T("{0} yüksek öncelikli", m.teams.filter(t=>t.risk==="P1").length)}`:T("Takım analizi yok"),"amber"]
 ];
 return `<div class="metrics">${boxes.map(([i,title,n,unit,sub,color])=>`<article><div class="bar"><strong class="muted">${title}</strong><span class="glyph ${color}">${icon(i)}</span></div><div class="value">${escape(n)} <small>${unit}</small></div><small>${sub}</small></article>`).join("")}</div>`;
}
const colors=new Map([["event","#7362df"],["http","#008e90"],["import","#3573c9"],["project","#ae650e"],["cargo","#985133"],["grpc","#205d8c"],["graphql","#b13980"],["rest","#087462"],[T("İhlal"),"#da425c"]]);
function graph(view=m,match=null){
 if(!view.nodes.length) return `<section><h2>${T("Servis haritası")}</h2>${empty(T("Grafik için --architecture ile servis bağlantılarını içeren bir analiz üretin."))}</section>`;
 // Visit providers first and fold consecutive rows to keep dependency chains short.
 const ids=new Map(m.nodes.map((name,index)=>[name,index]));
 const order=[], seen=new Set(), downstream=new Map();
 for(const e of view.edges){
   if(!downstream.has(e.provider)) downstream.set(e.provider,[]);
   downstream.get(e.provider).push(e.consumer);
 }
 const consumers=new Set(view.edges.map(e=>e.consumer));
 function visit(s){
   const queue=[s];
   for(let k=0;k<queue.length;k++){
     const id=queue[k];
     if(seen.has(id))continue;
     seen.add(id);order.push(id);
     const children=downstream.get(id)??[];
   children.sort((a,b)=>Number(downstream.has(a))-Number(downstream.has(b)));
   for(const child of children)queue.push(child);
   }
 }
 view.nodes.filter(s=>!consumers.has(s)).forEach(visit);
 view.nodes.forEach(visit);
 const cols=Math.min(3,order.length), rows=Math.ceil(order.length/cols);
 const pos=new Map(order.map((s,i)=>{
   const row=Math.floor(i/cols), col=i%cols;
   return [s,[(row%2?cols-1-col:col)*300+150,row*130+65]];
 }));
 const defs=[...colors.values()].map(c=>`<marker id="a${c.slice(1)}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto"><path fill="${c}" d="M0 0L10 5L0 10Z"/></marker>`).join("");
 const bad=new Set(), kinds=new Set();
 const links=view.edges.map(e=>{
   const kind=e.rules?.length?T("İhlal"):e.kind;
   if(e.rules?.length) bad.add(e.consumer);
   kinds.add(kind);
   const c=colors.get(kind)??"#7362df";
   const [x,y]=pos.get(e.consumer),[u,v]=pos.get(e.provider);
   const dx=Math.sign(u-x),dy=Math.sign(v-y);
   let d;
   if(!dy && Math.abs(u-x)===300) d=`M${x} ${y+dx*12}H${u-dx*112}`;
   else if(!dy) d=`M${x} ${y} C${x} ${y-78} ${u} ${y-78} ${u} ${y-35}`;
   else if(!dx && Math.abs(v-y)===130) d=`M${x-dy*15} ${y}V${v-dy*35}`;
   else{
     // Tur 7: run along the gaps between columns and rows, never across another service's box.
     const cx=x+(dx||1)*150, gy=v-dy*65;
     d=`M${x+(dx||1)*108} ${y}H${cx}V${gy}H${u}V${v-dy*35}`;
   }
   return `<path data-provider="${ids.get(e.provider)}" data-consumer="${ids.get(e.consumer)}" d="${d}" fill="none" stroke="${c}" stroke-width="2.5" marker-end="url(#a${c.slice(1)})"/>`;
 }).join("");
 const buttons=order.map(s=>{
   const [x,y]=pos.get(s);
   const caption=[m.owners.get(s),m.languages.get(s)].filter(Boolean).join(" · ")||T("Servis");
   return `<button data-node="${ids.get(s)}" class="node ${match?.(s)?"matched":""} ${bad.has(s)?"bad":""}" style="left:${100*x/(cols*300)}%;top:${y}px;width:${72/cols}%" title="${escape(s)}"><b>${escape(s)}</b><small>${escape(caption)}</small></button>`;
 }).join("");
 return `<section ${page===1?'id="workspace"':""}><div class="bar"><h2>${T("Servis haritası")}</h2>${page===0?link(1):tag(`${T("{0} bağlantı", view.edges.length)}`)}</div>
 ${page===1?mapTools()+'<div class="stage">':""}
 <div class="canvas"><div class="map" style="height:${rows*130}px"><svg viewBox="0 0 ${cols*300} ${rows*130}" preserveAspectRatio="none"><defs>${defs}</defs>${links}</svg>${buttons}</div></div>
 ${page===1?`<aside id="side" aria-live="polite"></aside></div>
 <div class="legend heatkey"><b>${T("İlişkili bulgu sayısı")}</b><span>0</span><span>1</span><span>2</span><span>3+</span> ${T("· İhlaller tüketiciye, sözleşme bulguları üretici ve doğrudan tüketiciye atanır.")}</div>
 <div class="legend space"><b>${T("Olası etki")}</b>${T("{0}{1} · Ortak veritabanları etki hesabına dahil edilmez.", tag(T("Doğrudan"),"green"), tag(T("Dolaylı")))}</div>`:""}
 <div class="legend">${T("{0} · Tüketici → Sağlayıcı · Ayrıntılar için servisi seçin", [...kinds].map(k=>`<span><i class="dot" style="background:${colors.get(k)??"#7362df"}"></i>${escape(k)}</span>`).join(""))}</div></section>`;
}
const link=i=>`<button class="link" data-page="${i}">${T("Tümünü gör →")}</button>`;
function teams(){
 const list=m.teams.slice(0,page===0?4:undefined);
 return `<section><div class="bar"><h2>${T("Takım etkisi")}</h2>${page===0?link(3):tag(T("Öncelik / 100"))}</div>
 <p class="space">${T("Risk önceliğine göre dağılım")}</p>${list.map((t,i)=>`<button class="team" data-team="${i}"><span class="bar"><span>${escape(t.team)} <small>${T("{0} servis", t.services.length)}</small></span><span>${tag(t.risk,t.risk==="P1"?"red":"amber")}　${escape(t.priority)}</span></span><div class="track"><div style="width:${Math.min(100,Math.max(0,Number(t.priority)))}%"></div></div></button>`).join("")||empty(m.alerts?T("Puanlanmış takım yok."):T("Takım bilgisi için --catalog ile analiz yapın."))}
 ${page===3 && m.alerts?["unassessed","uncatalogued"].map(k=>m.alerts[k]?.length?`<h3>${k==="unassessed"?T("Puanlanamayanlar"):T("Katalogda bulunmayanlar")}</h3>${evidence(m.alerts[k])}`:"").join(""):""}</section>`;
}
function patchPreview(){
 const r=m.data.remediation;
 if(!r)return "";
 const score=n=>n.toLocaleString(LOCALE);
 const languages=new Map([["typescript","TypeScript"],["python","Python"],["java","Java"],["go","Go"],["rust","Rust"],["csharp","C#"]]);
 return `<section id="patches"><div class="bar"><h2>${r.candidates.some(c=>c.moves)?T("Toplu geçiş önizlemesi"):T("Python yama önizlemesi")}</h2>${tag(T("{0} aday", r.candidates.length))}</div>
 <p>${T("Her aday özgün kaynaklara ayrı uygulanarak değerlendirilir. Paneldeki kararlar dosyalara yazılmaz.")}</p>
 ${r.candidates.map((c,i)=>{
   const cycles=[...new Set(c.delta.resolved.filter(v=>v.rule==="cycle").map(v=>v.path.join(" → ")))];
   const heading=c.moves?`${T("{0} dosya · {1} dil · {2} değişiklik", c.files.length, new Set(c.moves.map(x=>x.language)).size, c.moves.length)}`:
     `${escape(c.file)} · ${c.lines.join(", ")}`;
   const detail=c.moves?`<div class="hint">${c.risk==="high"?tag(T("Yüksek risk"),"red"):tag(T("Orta risk"),"amber")} ${tag(T("Statik doğrulama"))}
     <ul>${c.reasons.map(reason=>`<li>${escape(reason)}</li>`).join("")}</ul></div>
     ${c.moves.map(x=>`<div class="move-row">${tag(languages.get(x.language)??escape(x.language))} <b>${escape(x.file)}:${x.line}</b>
       <p>${escape(x.original)} → ${escape(x.replacement)}</p></div>`).join("")}`:
     `<p>${escape(c.original)} → <b>${escape(c.replacement)}</b></p>
      <p>${T("Aracı modül · {0}", escape(c.bridge))}<br>${T("Tanım · {0}", escape(c.definition))}</p>`;
   return `<div class="detail space"><div class="bar"><b>${heading}</b>
   ${tag("Uyum "+score(m.after.score)+" → "+score(c.delta.after.score),"green")}</div>
   ${detail}
   ${cycles.length?`<p>${T("Çözülen döngü · {0}", escape(cycles[0]))}</p>`:""}
   <div class="row actions">${tag(T("{0} giderilen ihlal", c.delta.resolved.length),"green")}${tag(T("0 yeni ihlal"))}${tag(T("Git ve AST kontrolü"))}</div>
   <pre class="patch-code">${c.patch.split(/\r?\n/).map(line=>`<span class="${line.startsWith("+")?"patch-plus":line.startsWith("-")?"patch-minus":""}">${escape(line)}</span>`).join("\n")}</pre>
   <div class="row actions"><button data-patch="${i}">${T("Git yamasını indir")}</button></div>
   <details class="space"><summary>${T("Geliştirici onayı")}</summary>
   <p>${T("Kaynağı ve farkı inceleyin. Uygulamak için aynı yerel önizleme komutuna aşağıdaki seçeneği ekleyin. Kaynak veya politika değişirse yeni önizleme gerekir.")}</p>
   <pre>--approve ${escape(c.approval)}</pre>
   ${c.moves?`<p>${T("Uygulamadan sonra geri almak için aynı komutta onay seçeneği yerine aşağıdakini kullanın. Çıktı dizinindeki yerel yedeği koruyun.")}</p>
   <pre>--rollback ${escape(c.approval)}</pre>`:""}</details></div>`;
 }).join("")}
 ${r.manual.map(row=>`<div class="detail space">${tag(T("Elle inceleme"),"amber")} <b>${escape(row.consumer)} → ${escape(row.provider)}</b>
 <p>${escape(row.target)} · ${escape(row.advice)}</p>${escape(row.cycle.join(" → "))}</div>`).join("")}</section>`;
}
function issues(){
 const review=page===5;
 return (review?patchPreview():"")+`<section><div class="bar"><h2>${review?T("Öneri incelemesi"):T("Risk ve ihlaller")}</h2>${page===0?link(2):`<input id="query" type="search" placeholder="${T("Bulgularda ara")}" aria-label="${T("Bulgularda ara")}">`}</div>
 ${review?`<div class="bar hint"><p>${T("Kararlar bu sekmede geçerlidir. Kod değişmez ve Jira’ya veri gönderilmez.")}</p><button id="save" ${current.decisions.size?"":"disabled"}>${T("Kararları indir ({0})", current.decisions.size)}</button></div>`:""}
 <div class="space">${m.issues.slice(0,page===0?4:undefined).map((v,i)=>`<button class="issue" data-issue="${i}">${tag(v.label,"red")}<span>${escape(v.title)}<small>${escape(v.detail)}</small></span>${tag(T(current.decisions.get(i)??PENDING),current.decisions.get(i)==="Onaylandı"?"green":"amber")}<span>›</span></button>`).join("")||empty(T("Bu raporda bulgu yok."))}</div><p id="nohits" hidden>${T("Eşleşme yok.")}</p></section>`;
}
function drift(){
 const d=m.delta;
 if(!d?.before) return `<section><h2>${T("PR karşılaştırması")}</h2>${empty(T("Bu raporda karşılaştırma yok. Önceki ve sonraki mimariyi görmek için archguard.py pr ile üretilmiş bir rapor seçin."))}</section>`;
 return `<section><h2>${T("Bağımlılık uyumu")}</h2>${[d.before,d.after].map((a,i)=>`<div class="detail space"><div class="bar"><b>${i?T("PR sonrası"):T("PR öncesi")} · ${escape(i?m.data.head:m.data.ancestor??m.data.base)}</b>${tag(a.score==null?T("Ölçülemedi"):`${a.score} / 100`)}</div><div class="track"><div style="width:${Number(a.score)}%"></div></div>${T("{0} bağımlılık · {1} uyumsuz", escape(a.dependencies), escape(a.noncompliant))}</div>`).join("")}${tag(`${T("{0} devam eden ihlal", d.existing)}`)}</section>
 <div class="split">${[d.introduced,d.resolved].map((list,i)=>`<section><h2>${T("{0} ihlaller ({1})", i?T("Giderilen"):T("Yeni"), list.length)}</h2>${list.map(v=>`<details class="detail space"><summary>${tag(labels.get(v.rule)??v.rule,i?"green":"red")} ${escape(v.path.join(" → "))}</summary>${evidence(v)}</details>`).join("")}</section>`).join("")}</div>`;
}
function connections(node,view=m){
 const edges=view.edges.filter(e=>node===undefined||[e.consumer,e.provider].includes(node));
 const db=view.databases.filter(d=>node===undefined||d.services.includes(node));
 const routes=view.endpoints.filter(r=>node===undefined||r.service===node);
 const rest=routes.map(r=>`<details class="detail space"><summary>${tag(r.method,"green")} ${escape(r.path)} · ${escape(r.service)}</summary>${empty(r.file+" · "+r.line)}</details>`).join("");
 return rest+[...edges,...db].map(e=>`<details class="detail space"><summary>${tag(e.kind??T("Veritabanı"),e.rules?.length?"red":"")} ${escape(e.resource?e.services.join(" · "):`${e.consumer} → ${e.provider}`)} <small>${escape(e.resource??e.target)}</small></summary>${evidence(e.evidence)}</details>`).join("");
}
function workspaceSummary(){
 const w=m.data.workspace;
 if(!w)return "";
 const rows=w.repositories.map(r=>{
   const services=Object.entries(w.services).filter(([,info])=>info.repository===r.id);
   const list=services.map(([name,info])=>escape(name)+" · "+escape(info.team||T("Takım bilinmiyor"))).join(", ");
   return `<p><b>${escape(r.id)}</b> · <code>${escape(String(r.ancestor).slice(0,8))} → ${escape(String(r.head).slice(0,8))}</code> · ${list||T("Servis yok")}</p>`;
 }).join("");
 return `<section class="space"><div class="bar"><h2>${T("{0} Git deposu", w.repositories.length)}</h2>${tag(T("{0} depolar arası bağlantı", escape(w.crossRepositoryEdges)))}</div>
 ${rows}<small>${T("Kaynak taraması · {0} önbellekten · {1} yeni · {2} aynı çalışmada tekrar kullanıldı", escape(w.cache.hits), escape(w.cache.misses), escape(w.cache.reused))}</small></section>`;
}
function explorer(){
 const options=values=>[...new Set(values)].filter(x=>typeof x==="string"&&x).sort().map(x=>`<option>${escape(x)}</option>`).join("");
 return `<section class="filters">
 <input type="search" id="service" placeholder="${T("Servis ara…")}" aria-label="${T("Servis ara")}">
 ${m.data.workspace?`<select id="repository" aria-label="Depo"><option value="">${T("Tüm depolar")}</option>${options(m.data.workspace.repositories.map(r=>r.id))}</select>`:""}
 <select id="kind" aria-label="${T("Bağlantı türü")}"><option value="">${T("Tüm türler")}</option>${options(m.edges.map(e=>e.kind))}${m.endpoints.length?T("<option value=\"REST\">REST rotaları<\/option>"):""}${m.databases.length?T("<option>Veritabanı<\/option>"):""}</select>
 <select id="owner" aria-label="${T("Takım")}"><option value="">${T("Tüm takımlar")}</option>${options(m.owners.values())}</select>
 <label><input type="checkbox" id="violations"> ${T("Yalnızca ihlaller")}</label>
 <button id="reset">${T("Sıfırla")}</button></section><div id="matches" aria-live="polite">${filtered()}</div>`;
}
function filtered(query="",kind="",owner="",violations=false,repo=""){
 const match=s=>s.toLowerCase().includes(query.trim().toLowerCase()) && (!owner||m.owners.get(s)===owner)
   && (!repo||m.data.workspace?.services?.[s]?.repository===repo);
 const edges=m.edges.filter(e=>(!kind||kind===e.kind)&&(!violations||e.rules?.length)&&
   (match(e.consumer)||match(e.provider)));
 const databases=violations||kind&&kind!=="Veritabanı"?[]:m.databases.filter(db=>db.services.some(match));
 const endpoints=violations||kind&&kind!=="REST"?[]:m.endpoints.filter(r=>match(r.service));
 const nodes=[...new Set([...endpoints.map(r=>r.service),...edges.flatMap(e=>[e.consumer,e.provider]),...databases.flatMap(db=>db.services)])];
 if(!nodes.length)return `<section>${empty(m.nodes.length?T("Bu filtrelerle eşleşen bağlantı yok."):T("Bu raporda bağlantı verisi yok."))}</section>`;
 const view={edges,databases,endpoints,nodes};
 const count=nodes.filter(match).length;
 return `<div class="space muted">${T("{0} eşleşen servis · {1} bağlantılı servis · {2} ortak veritabanı · {3} REST rotası", count, nodes.length-count, databases.length, endpoints.length)}</div>`+
 graph(view,query||owner||repo?match:null)+`<section><h2>${T("Bağlantılar ve kod kanıtları")}</h2>${connections(undefined,view)}</section>`;
}
function routes(f){
 const impact=f.impact;
 if(!Array.isArray(impact?.direct))return "";
 const paths=[...impact.direct.map(s=>[s]),...Object.values(impact.potential??{})];
 const edges=Array.isArray(impact.edges)?impact.edges:[];
 const rows=[];
 for(const path of paths){
   if(!Array.isArray(path)||!path.length||!path.every(s=>typeof s==="string"))continue;
   const roots=new Set(edges.filter(e=>e?.subscriber?.service===path[0]&&e.publisher?.topic===f.contract)
     .map(e=>e.publisher.service).filter(s=>typeof s==="string"));
   if(!roots.size)roots.add(null);
   for(const root of roots){
     const chain=root?[root,...path]:path;
     const steps=chain.map((s,j)=>{
       const i=m.nodes.indexOf(s);
       const type=root&&j===0?"source":j===chain.length-1?"target":"";
       return `<button class="${type}" ${i<0?"disabled":`data-node="${i}"`}><b>${escape(s)}</b><small>${escape(m.owners.get(s)??"")}</small></button>`;
     }).join('<span aria-hidden="true">→</span>');
     rows.push(`<div class="route">${tag(path.length===1?T("Doğrudan"):T("Potansiyel"),path.length===1?"red":"amber")}${steps}</div>`);
   }
 }
 if(!rows.length)return "";
 return `<section><div class="bar"><h2>${T("Etki yolları")}</h2>${tag(f.field??f.rule)}</div>
 <p class="space">${escape(f.contract)} · ${f.protocol?T("Etki, API sağlayıcısından çağrıyı yapan servise ilerler."):T("Olay akışı yayıncıdan aboneye ilerler. Kaynak bilinmiyorsa yol ilk aboneden başlar.")}</p>${rows.join("")}</section>`;
}
function impactView(){
 return m.data.findings.map(routes).join("")||`<section>${empty(T("Raporda sözleşmeye bağlı etki yolu yok."))}</section>`;
}
const archiveKey="archguard.v1:"+location.pathname;
function readArchive(){
 try{
   const list=JSON.parse(localStorage.getItem(archiveKey)??"[]");
   if(!Array.isArray(list))return null;
   for(const r of list){
     if(typeof r.name!=="string"||!Number.isFinite(r.saved))return null;
     model(r.data);
   }
   return list;
 }catch{return null;}
}
function sameReport(a,b){
 return a.name===b.name && !!a.demo===!!b.demo && JSON.stringify(a.data)===JSON.stringify(b.data);
}
let archive;
function historyView(){
 archive=readArchive();
 const stored=archive?.some(r=>sameReport(r,current));
 const rows=archive?.map((r,i)=>{
   const a=model(r.data);
   return `<div class="bar detail">
    <div><h3>${r.demo?T("Örnek · "):""}${escape(r.name)}</h3>
    <small>${new Date(r.saved).toLocaleString(LOCALE)} · ${escape(r.data.head?String(r.data.head).slice(0,10):r.data.decision?.id??"")}</small></div>
    <div class="row actions">${tag(`Uyum ${a.after?.score??"—"}`)}${tag(`${T("{0} bulgu", a.issues.length)}`,a.issues.length?"red":"green")}
    <button data-open="${i}">${T("Aç")}</button><button data-remove="${i}">${T("Kaldır")}</button></div></div>`;
 }).join("");
 return `<section><div class="bar"><h2>${T("Analiz geçmişi")}</h2><div class="row actions">
 <button id="download">${T("Raporu indir")}</button>
 <button class="primary" id="archive" ${stored||!archive?"disabled":""}>${stored?"Kaydedildi":T("Geçerli raporu kaydet")}</button></div></div>
 <p class="space">${T("Raporun tamamı bu tarayıcıda bu dosya için saklanır. Kararlar kaydedilmez. Tarihler kayıt zamanını gösterir. Kalıcı bir kopya için raporu indirin.")}</p>
 ${archive?rows||empty(T("Henüz kayıt yok.")) : empty(T("Yerel depoya erişilemiyor. Raporu indirip daha sonra içe aktarabilirsiniz."))}</section>`;
}
function updateArchive(index){
 try{
   const list=readArchive();
   if(!list)throw Error();
   if(index==null){
     const {name,demo,data}=current;
     if(!list.some(r=>sameReport(r,current)))list.unshift({name,demo:!!demo,data,saved:Date.now()});
   }else{
     const row=archive[index];
     const found=list.findIndex(r=>r.saved===row.saved&&sameReport(r,row));
     if(found>=0)list.splice(found,1);
   }
   localStorage.setItem(archiveKey,JSON.stringify(list));
   $("#error").textContent="";
   show(7);
 }catch{
   $("#error").textContent=T("Geçmiş güncellenemedi. Tarayıcı depolama iznini ve boş alanı kontrol edin.");
 }
}
function openSaved(index){
 const row=archive[index];
 const i=reports.findIndex(r=>sameReport(r,row));
 if(i>=0)activate(i);
 else activate(reports.push({name:row.name,data:row.data,demo:row.demo})-1);
}
function show(i){
 sizing?.disconnect();
 page=i;
 const navFocused=$("nav").contains(document.activeElement);
 $("nav").innerHTML=titles.map((t,j)=>`<button data-page="${j}" ${j===i?'class="active" aria-current="page"':""}>${icon(j)}${t}</button>`).join("");
 const failed=m.data.result==="FAILED";
 const gaps=[...(m.after?.unresolvedTopics??[]),...(m.after?.unresolvedReferences??[])];
 const views=[()=>metrics()+workspaceSummary()+`<div class="split">${graph()}${teams()}</div>`+issues(),
   explorer,issues,teams,drift,issues,impactView,historyView,simulationView,adviceView,executiveView,twinView];
 $("main").innerHTML=`<div class="bar"><div><h1>${titles[i]}</h1><p>${current.demo?T("Örnek analiz"):T("Yerel rapor")} · ${escape(current.name)} · ${escape(m.data.decision?.id??T("ADR belirtilmedi"))}</p></div>${tag(failed?T("●  Kontrol başarısız"):T("✓  Kontrol geçti"),failed?"red":"green")}</div>
 ${gaps.length?`<details class="hint"><summary>${T("Çözümlenemeyen bağlantılar ({0})", gaps.length)}</summary>${evidence(gaps)}</details>`:""}${views[i]()}`;
 if(i===1)mountExplorer();
 if(i===8&&$("#scenario"))mountSimulation();
 if(i===9)mountAdvice();
 if(i===10)mountExecutive();
 if(i===11&&m.data.twin)mountTwin();
 if(i===0){
   if(m.data.remediation){
     const patches=document.createElement("button");
     patches.dataset.page="5";
     patches.textContent=m.data.remediation.candidates.some(c=>c.moves)?T("Geçiş paketini incele →"):T("Yamaları incele →");
     $("main > .bar").append(patches);
   }
   if(m.data.twin){
     const twin=document.createElement("button");
     twin.dataset.page="11";
     twin.textContent=T("Dijital ikiz · {0} sürüm →", m.data.twin.versions.length);
     $("main > .bar").append(twin);
   }
   const shortcut=document.createElement("button");
   shortcut.dataset.page="10";
   shortcut.textContent=T("Yönetici özeti →");
   $("main > .bar").append(shortcut);
 }
 if(navFocused)$("nav button.active").focus({preventScroll:true});
 $("nav button.active").scrollIntoView({block:"nearest",inline:"nearest"});
}
function dialog(title,body){
 $("#title").textContent=title;
 $("#body").innerHTML=body;
 $("dialog").showModal();
}
function inspect(i){
 const v=m.issues[i];
 dialog(T("Bulgu incelemesi"),`<div class="space">${tag(v.label,"red")} ${tag(T(current.decisions.get(i)??PENDING))}</div><h3>${escape(v.title)}</h3><p>${escape(v.detail)}</p>
 <div class="hint"><b>${T("Düzeltme önerisi")}</b><p>${escape(v.suggestion)}</p></div>
 <details><summary>${T("Kod kanıtları ve etki yolları")}</summary>${evidence(v.raw)}</details>
 <p class="space">${T("Bu karar yalnızca yerel inceleme içindir. Değişiklik uygulanmaz.")}</p>
 <div class="row actions"><button class="primary" data-vote="${i}" value="Onaylandı">${T("Öneriyi onayla")}</button><button data-vote="${i}" value="Reddedildi">${T("Reddet")}</button>${current.decisions.has(i)?`<button data-vote="${i}">${T("Geri al")}</button>`:""}</div>`);
}
function save(){
 const review={report:current.name,head:m.data.head,adr:m.data.decision?.sha256,localOnly:true,
   decisions:Array.from(current.decisions,([i,decision])=>({decision,suggestion:m.issues[i].suggestion,finding:m.issues[i].raw}))};
 download(review,"archguard-review.json");
}
function download(review,name){
 const a=document.createElement("a");
 const blob=review instanceof Blob?review:new Blob([JSON.stringify(review,null,2)],{type:"application/json"});
 a.href=URL.createObjectURL(blob);
 a.download=name;
 a.click();
 setTimeout(()=>URL.revokeObjectURL(a.href),1000);
}
document.addEventListener("click",event=>{
 const b=event.target.closest("button");
 if(!b)return;
 const d=b.dataset;
 if(d.patch!=null){
   const c=m.data.remediation.candidates[+d.patch];
   download(new Blob([c.patch],{type:"text/x-diff"}),c.approval+".patch");
 }
 if(b.id==="reset")show(1);
 if(b.id==="download")download(current.data,"archguard-report.json");
 if(b.id==="archive")updateArchive();
 if(d.open!=null)openSaved(+d.open);
 if(d.remove!=null&&confirm(T("Bu kaydı yerel geçmişten kaldırmak istiyor musunuz?")))updateArchive(+d.remove);
 if(d.page!=null)show(+d.page);
 if(d.node!=null){
   const s=m.nodes[d.node];
   document.querySelectorAll(".node").forEach(n=>n.classList.toggle("chosen",n===b));
   dialog(s,empty(m.owners.get(s)??T("Takım bilgisi yok"))+connections(s));
 }
 if(d.team!=null){
   const t=m.teams[d.team];
   dialog(t.team,t.services.map(s=>`<div class="detail space"><div class="bar"><b>${escape(s.service)}</b>${tag(`${s.score} / 100`)}</div>${s.evidence.map(empty).join("")}</div>`).join(""));
 }
 if(d.issue!=null)inspect(+d.issue);
 if(d.vote!=null){
   if(b.value)current.decisions.set(+d.vote,b.value);
   else current.decisions.delete(+d.vote);
   $("dialog").close();
   show(5);
 }
 if(b.id==="close")$("dialog").close();
 if(b.id==="import")$("#files").click();
 if(b.id==="save")save();
});
$("main").addEventListener("input",e=>{
 if(page===1){
   $("#matches").innerHTML=filtered($("#service").value,$("#kind").value,$("#owner").value,$("#violations").checked,$("#repository")?.value);
   mountExplorer();
   return;
 }
 if(e.target.id!=="query")return;
 const buttons=[...document.querySelectorAll(".issue")];
 for(const b of buttons)b.style.display=b.textContent.toLocaleLowerCase(LANG).includes(e.target.value.toLocaleLowerCase(LANG))?"":"none";
 $("#nohits").hidden=!buttons.length||buttons.some(b=>!b.style.display);
});
$("#reports").onchange=e=>activate(+e.target.value);
$("#files").onchange=async e=>{
 const input=e.target;
 $("#error").textContent="";
 for(const file of input.files){
   try{
     const data=JSON.parse(await file.text());
     model(data);
     reports.push({name:file.name,data});
     activate(reports.length-1);
   }catch{
     $("#error").textContent+=`${T("{0} okunamadı. ArchGuard v1 JSON raporu seçin.", file.name)} `;
   }
 }
 input.value="";
};
setupPreferences($("#lang"),$("#theme"));
if(reports.length)activate(0);
