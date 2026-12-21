// Re-evaluate resolved dependency sites only. Never edit the analysis objects.
function policyRules({consumer,provider},policy){
 const layer=s=>Object.hasOwn(policy.layers,s)?policy.layers[s]:undefined;
 const from=layer(consumer),to=layer(provider);
 const rules=[];
 if(!from||!to)rules.push("unmapped");
 else if(!policy.allows[from].includes(to))rules.push("layer");
 if(policy.forbidden.some(([a,b])=>a===consumer&&b===provider))rules.push("forbidden");
 return rules;
}

function complianceScore(total,bad){
 if(!total)return null;
 const pct=100*(total-bad)/total;
 // Match Python round(..., 2) at exact binary half-cent ties.
 return Number.isInteger(pct*8)&&!Number.isInteger(pct*4)
   ?(Math.floor(pct*100)+(Math.floor(pct*100)%2))/100:Number(pct.toFixed(2));
}

function inspectScenario(edges,policy){
 const graph=new Map(),incoming=new Map();
 for(const {consumer,provider} of edges){
   if(!graph.has(consumer))graph.set(consumer,new Set());
   if(graph.get(consumer).has(provider))continue;
   graph.get(consumer).add(provider);
   incoming.set(provider,(incoming.get(provider)??0)+1);
 }
 // Peel acyclic sources once; only remaining vertices can belong to cycles.
 const roots=[...graph.keys()].filter(s=>!incoming.has(s));
 for(let i=0;i<roots.length;i++){
   for(const child of graph.get(roots[i])??[]){
     incoming.set(child,incoming.get(child)-1);
     if(!incoming.get(child))roots.push(child);
   }
 }
 // One shortest return path witnesses a cycle, even when cycles overlap.
 function cycle(source,target){
   if(!incoming.get(source)||!incoming.get(target))return null;
   const prev=new Map([[target,null]]), queue=[target];
   for(let k=0;k<queue.length;k++){
     const s=queue[k];
     if(s===source){
       const path=[];
       for(let n=s;n!==null;n=prev.get(n))path.push(n);
       return [source,...path.reverse()];
     }
     for(const next of [...(graph.get(s)??[])].sort()){
       if(prev.has(next))continue;
       prev.set(next,s);
       queue.push(next);
     }
   }
   return null;
 }
 let bad=0;
 const violations=new Map();
 for(const edge of edges){
   const {consumer,provider,kind,target}=edge;
   const rules=policy?policyRules(edge,policy):(edge.rules??[]).filter(r=>r!=="cycle");
   const loop=cycle(consumer,provider);
   if(loop)rules.push("cycle");
   if(rules.length)bad++;
   for(const rule of rules){
     const key=JSON.stringify([consumer,provider,kind,target,rule]);
     violations.set(key,{rule,kind,target,path:rule==="cycle"?loop:[consumer,provider]});
   }
 }
 const total=edges.length;
 const score=complianceScore(total,bad);
 return {total,bad,score,violations};
}

function simulate(edges,policy,source,addition=null){
 const before=inspectScenario(edges,policy);
 const next=addition?[...edges,addition]:edges.filter(e=>e.consumer!==source&&e.provider!==source);
 const after=inspectScenario(next,policy);
 const diff=(a,b)=>[...a].filter(([k])=>!b.has(k)).map(([,v])=>v);
 const affected=downstreamDistances(source,edges);
 if(!addition)affected.delete(source);
 const disconnected=addition?[]:edges.filter(e=>e.provider===source);
 return {before,after,affected,disconnected,
   introduced:diff(after.violations,before.violations),
   resolved:diff(before.violations,after.violations)};
}

function simulationView(){
 if(!m.nodes.length||m.after?.dependencies!==m.edges.length||
   m.edges.some(e=>!Array.isArray(e.rules)||typeof e.kind!=="string"||typeof e.target!=="string")){
   return `<section>${empty(T("Simülasyon için bağlantıları ve kuralları içeren eksiksiz bir mimari rapor seçin."))}</section>`;
 }
 const options=m.nodes.slice().sort().map(s=>`<option value="${escape(s)}">${escape(s)}</option>`).join("");
 return `<section id="scenario">
 <div class="bar"><h2>${T("Değişiklik senaryosu")}</h2>${tag(T("Yerel önizleme"))}</div>
 <div class="simform">
 <label>${T("İşlem")}<select id="operation"><option value="remove">${T("Servisi kaldır")}</option><option value="add">${T("Bağımlılık ekle")}</option></select></label>
 <label><span id="subject">${T("Servis")}</span><select id="source">${options}</select></label>
 <label hidden>${T("Sağlayıcı")}<select id="provider">${options}</select></label>
 <label hidden>${T("Tür")}<select id="protocol"><option>http</option><option>event</option><option>import</option></select></label>
 <button id="restart">${T("Sıfırla")}</button></div>
 <p>${T("Her seçim özgün rapordan hesaplanır. Kod, analiz geçmişi ve Jira kayıtları değişmez.")}</p>
 </section><div id="outcome" aria-live="polite"></div>`;
}

function mountSimulation(){
 const source=$("#source"),provider=$("#provider"),operation=$("#operation"),protocol=$("#protocol");
 // Imported reports must never inherit a demo policy.
 const policy=current.policy;
 const known=policy&&m.edges.every(e=>{
   const expected=policyRules(e,policy);
   const actual=e.rules.filter(r=>r!=="cycle");
   return expected.length===actual.length&&expected.every(r=>actual.includes(r));
 });
 const owners=new Map([...Object.entries(current.teams??{}),...m.owners]);
 function render(){
   const adding=operation.value==="add",s=source.value,p=provider.value;
   $("#subject").textContent=adding?T("Tüketici"):T("Servis");
   provider.parentElement.hidden=protocol.parentElement.hidden=!adding;
   const out=$("#outcome");
   if(adding&&(p===s||m.edges.some(e=>e.consumer===s&&e.provider===p&&e.kind===protocol.value))){
     out.innerHTML=`<section>${empty(p===s?T("İki farklı servis seçin."):T("Aynı türde bağlantı zaten var. Farklı bir servis çifti veya tür seçin."))}</section>`;
     return;
   }
   const addition=adding?{consumer:s,provider:p,kind:protocol.value,target:T("Simülasyon")}:null;
   const result=simulate(m.edges,known?policy:null,s,addition);
   const {before,after,disconnected,affected,introduced,resolved}=result;
   if(before.score!==m.after.score||before.bad!==m.after.noncompliant){
     out.innerHTML=`<section>${empty(T("Raporun puanı bağlantılardan doğrulanamadı. Analizi yeniden üretin."))}</section>`;
     return;
   }
   const partial=adding&&!known;
   const score=n=>n==null?T("Ölçülemez"):n.toLocaleString(LOCALE);
   const people=new Map();
   for(const [name,hops] of affected){
     const team=owners.get(name)??null;
     if(!people.has(team))people.set(team,[]);
     people.get(team).push({name,hops});
   }
   const teamCount=people.size-Number(people.has(null));
   const card=(title,value,caption)=>`<article><strong class="muted">${title}</strong><div class="simvalue">${escape(value)}</div><small>${escape(caption)}</small></article>`;
   const changes=(rows,title,color)=>`<section><h2>${title} (${rows.length})</h2>${rows.map(v=>`
     <div class="detail space">${tag(labels.get(v.rule)??v.rule,color)} <b>${escape(v.path.join(" → "))}</b>
     <p>${escape(v.kind)} · ${escape(v.target)}</p></div>`).join("")||empty(T("Bu grupta değişiklik yok."))}</section>`;
   const owner=owners.get(s)??T("Takım bilinmiyor");
   const heading=adding?`${s} → ${p} · ${protocol.value}`:`${T("{0} kaldırılırsa", s)}`;
   out.innerHTML=`
   <div class="bar space"><h2>${escape(heading)}</h2>${tag(adding?`${T("Sağlayıcı · {0}", owners.get(p)??T("Takım bilinmiyor"))}`:`${T("Kaldırılan servis · {0}", owner)}`)}</div>
   ${partial?`<p class="hint">${T("{0} Yeni bağlantı için yalnızca döngüler denetlendi. Tam puan için paneli aynı --architecture dosyasıyla üretin.", policy?T("Politika raporla uyuşmuyor."):T("Bu rapora mimari politika eklenmemiş."))}</p>`:""}
   <div class="metrics">
   ${card(T("Bağımlılık uyumu"),`${score(before.score)} → ${partial?"?":score(after.score)}`,T("100 üzerinden · ADR hariç"))}
   ${card(T("Bağlantılar"),`${before.total} → ${after.total}`,partial?T("Uyumsuzluk sayısı bilinmiyor"):`${T("{0} → {1} uyumsuz bağlantı", before.bad, after.bad)}`)}
   ${card(T("Yeni ihlaller"),partial?`${T("{0} döngü ihlali", introduced.length)}`:introduced.length,`${T("{0} ihlal grafikten çıktı", resolved.length)}`)}
   ${card(T("Olası etki"),`${T("{0} servis", affected.size)}`,`${T("{0} takım · {1} takımı bilinmeyen servis", teamCount, people.get(null)?.length??0)}`)}
   </div>
   ${adding?"":`<section><h2>${T("Sağlayıcısını kaybeden bağlantılar ({0})", disconnected.length)}</h2>
   ${empty(T("Puan kalan grafik üzerinden hesaplanır. Puanın yükselmesi veya aynı kalması, tüketicilerin çalışmaya devam edeceği anlamına gelmez."))}
   ${disconnected.map(e=>`<div class="step space">${tag(e.kind,"red")} ${escape(e.consumer)} → ${escape(s)} · ${escape(e.target)}</div>`).join("")}</section>`}
   <div class="split simgrid">${changes(introduced,partial?T("Yeni döngü ihlalleri"):T("Yeni ihlaller"),"red")}${changes(resolved,T("Grafikten çıkan ihlaller"),"green")}</div>
   <section><h2>${T("Takımlar ve olası etki")}</h2>
   ${empty(adding?T("Değişen tüketici ve ona bağımlı servisler gösterilir. Mevcut sağlayıcı ayrıca belirtilir."):T("Kaldırılan servise doğrudan veya dolaylı bağımlı servisler gösterilir."))}
   ${[...people].map(([team,services])=>`<div class="detail space"><h3>${escape(team??T("Takım bilinmiyor"))}</h3>
   <div class="row actions space">${services.map(({name,hops})=>tag(`${name} · ${hops?`${T("{0} adım", hops)}`:T("Değişen tüketici")}`,hops>1?"":"amber")).join("")}</div></div>`).join("")}
   <small>${T("Çözümlenemeyen referanslar ve ortak veritabanları etki hesabına dahil değildir.")}</small></section>`;
 }
 function reset(){
   operation.value="remove";
   source.value=m.nodes.includes("billing")?"billing":m.nodes[0];
   provider.value=m.nodes.find(n=>n!==source.value)??source.value;
   protocol.value="http";
   render();
 }
 $("#restart").onclick=reset;
 $("#scenario").onchange=render;
 reset();
}
