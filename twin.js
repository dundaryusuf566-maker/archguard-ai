// All scenarios are derived from the selected release, never from a previous simulation.
function validateTwin(twin){
 const fail=()=>{throw Error("Dijital ikiz verisi tutarsız.");};
 const count=n=>Number.isSafeInteger(n)&&n>=0;
 const name=s=>typeof s==="string"&&s.trim().length>0;
 if(!Array.isArray(twin?.versions)||twin.versions.length<2)fail();
 for(const v of twin.versions){
   const h=v.health;
   if(!name(v.label)||!v.commits||!v.services||!Array.isArray(v.edges)||!Array.isArray(v.ranking)||
      !["services","owned","dependencies","noncompliant","cyclicServices","unresolvedTopics","unresolvedReferences"]
        .every(k=>count(h[k]))||h.dependencies!==v.edges.length||h.services!==Object.keys(v.services).length||
      h.services!==v.ranking.length||h.owned>h.services||h.cyclicServices>h.services||
      h.score!==complianceScore(h.dependencies,h.noncompliant))fail();
   const known=s=>name(s)&&Object.hasOwn(v.services,s)&&v.services[s];
   for(const e of v.edges){
     if(!known(e.consumer)||!known(e.provider)||!name(e.kind)||!name(e.target)||
        !Array.isArray(e.rules)||!e.rules.every(name))fail();
   }
   if(v.edges.filter(e=>e.rules.length).length!==h.noncompliant)fail();
   for(const row of v.ranking){
     if(!known(row.service)||![row.direct,row.reachable,row.teams,row.critical].every(count))fail();
   }
 }
}

function twinDiff(left,right){
 const index=v=>new Map(v.edges.map(e=>[JSON.stringify([e.consumer,e.provider,e.kind,e.target]),e]));
 const a=index(left),b=index(right);
 const diff=(one,two)=>[...one].filter(([key])=>!two.has(key)).map(([,edge])=>edge);
 const changed=[...b].filter(([key,e])=>a.has(key)&&
   JSON.stringify([...a.get(key).rules].sort())!==JSON.stringify([...e.rules].sort()))
   .map(([key,e])=>({...e,previous:a.get(key).rules}));
 return {added:diff(b,a),removed:diff(a,b),changed};
}

function twinScenario(version,service,operation=null){
 const removed=[],remaining=[];
 for(const edge of version.edges){
   const cut=operation?(edge.provider===service&&edge.kind===operation.kind&&edge.target===operation.target):
     (edge.provider===service||edge.consumer===service);
   (cut?removed:remaining).push(edge);
 }
 const direct=new Set(removed.filter(e=>e.provider===service).map(e=>e.consumer));
 const children=new Map();
 for(const e of remaining){
   if(!children.has(e.provider))children.set(e.provider,new Set());
   children.get(e.provider).add(e.consumer);
 }
 const paths=new Map(),queue=[...direct].sort();
 for(const s of queue)paths.set(s,[service,s]);
 for(let i=0;i<queue.length;i++){
   const s=queue[i];
   for(const n of children.get(s)??[]){
     if(n===service||paths.has(n))continue;
     paths.set(n,[...paths.get(s),n]);
     queue.push(n);
   }
 }
 return {direct,paths,removed,after:inspectScenario(remaining,null)};
}

function twinView(){
 const versions=m.data.twin?.versions;
 if(!versions)return `<section><h2>Git sürümleri gerekli</h2><p>Çoklu depo raporunu açın. Örnek oluşturmak için <code>python tools/project.py demo --twin</code> komutunu kullanabilirsiniz.</p></section>`;
 const pct=n=>n==null?"—":n.toLocaleString("tr-TR");
 return `<section><div class="bar"><h2>Bağımlılık uyumu</h2>${tag(versions.length+" sürüm")}</div>
 <p>Bir sürümü seçerek değişen bağlantıları ve servis etkisini inceleyin. Tüm sürümler aynı politikayla değerlendirildi.</p>
 <div class="twin-series">${versions.map((v,i)=>`<button type="button" data-version="${i}" aria-pressed="false">
 <small>${i+1} / ${versions.length}</small><b>${escape(v.label)}</b>
 <strong>${pct(v.health.score)} <small>/ 100</small></strong>
 <span class="track"><span style="width:${Number(v.health.score)}%"></span></span>
 <small>${v.health.noncompliant} uyumsuz · ${v.health.dependencies} bağlantı</small></button>`).join("")}</div>
 <div class="simform"><label>Karşılaştırma noktası<select id="twinFrom"></select></label>
 <label>İncelenen sürüm<select id="twinTo">${versions.map((v,i)=>`<option value="${i}">${escape(v.label)}</option>`).join("")}</select></label></div>
 <div id="twinDelta" aria-live="polite"></div></section>
 <div id="twinHealth"></div>
 <div class="split space"><section><h2>Kritik servisler</h2><p>Olası etki alanına göre sıralanır. Aynı servise giden birden çok yol tek kez sayılır.</p>
 <div id="twinRanking"></div></section>
 <section><h2>Değişiklik simülasyonu</h2>
 <div class="simform"><label>Sağlayıcı<select id="twinService"></select></label>
 <label>Senaryo<select id="twinOperation"></select></label></div>
 <div id="twinOutcome" aria-live="polite"></div></section></div>`;
}

function mountTwin(){
 const versions=m.data.twin.versions;
 const from=$("#twinFrom"),to=$("#twinTo"),service=$("#twinService"),operation=$("#twinOperation");
 const label=e=>`${escape(e.consumer)} → ${escape(e.provider)} · ${escape(e.kind)} · ${escape(e.target)}`;
 const rules=list=>list.map(r=>escape(labels.get(r)??r)).join(", ")||"Uyumlu";
 const score=v=>v==null?"—":v.toLocaleString("tr-TR");
 const metric=(name,value,sub)=>`<article><strong class="muted">${name}</strong><div class="simvalue">${value}</div><small>${sub}</small></article>`;
 let options=[];
 function scenario(){
   const v=versions[+to.value],s=service.value;
   if(!s){$("#twinOutcome").innerHTML=empty("Bu sürümde servis yok.");return;}
   const r=twinScenario(v,s,options[+operation.value]??null);
   const teams=new Set([...r.paths.keys()].map(n=>v.services[n].team).filter(Boolean));
   $("#twinOutcome").innerHTML=`<div class="bar">${tag(r.direct.size+" doğrudan","red")} ${tag((r.paths.size-r.direct.size)+" dolaylı","amber")} ${tag(teams.size+" bilinen takım")}</div>
   <p>${r.removed.length} bağlantı çıkarılırsa kalan grafiğin uyumu ${score(v.health.score)} → ${score(r.after.score)}.</p>
   <p class="hint">Puan, kalan bağlantıları ölçer. Yüksek puan servislerin çalışmaya devam edeceğini göstermez.</p>
   ${[...r.paths].map(([name,path])=>`<div class="detail space"><b>${path.map(escape).join(" → ")}</b>
   <p>${escape(v.services[name].team??"Takım bilinmiyor")} · ${escape(v.services[name].repository??"Depo bilinmiyor")}</p></div>`).join("")||empty("Bu servisi kullanan bağlantı bulunamadı.")}`;
 }
 function selectService(){
   const v=versions[+to.value];
   options=[...new Map(v.edges.filter(e=>e.provider===service.value).map(e=>[JSON.stringify([e.kind,e.target]),e])).values()];
   operation.innerHTML='<option value="-1">Servisi kaldır</option>'+options.map((e,i)=>`<option value="${i}">Kaldır · ${escape(e.kind)} · ${escape(e.target)}</option>`).join("");
   scenario();
 }
 function compare(){
   const a=versions[+from.value],b=versions[+to.value],d=twinDiff(a,b);
   const changes=(name,edges)=>`<details class="detail space"><summary>${name} (${edges.length})</summary>
   ${edges.map(e=>`<p>${label(e)} · ${e.previous?rules(e.previous)+" → ":""}${rules(e.rules)}</p>`).join("")}</details>`;
   const services=(x,y)=>Object.keys(x.services).filter(n=>!Object.hasOwn(y.services,n)).map(escape).join(", ")||"—";
   const delta=a.health.score==null||b.health.score==null?null:Number((b.health.score-a.health.score).toFixed(2));
   $("#twinDelta").innerHTML=`<div class="bar"><h3>${escape(a.label)} → ${escape(b.label)}</h3>
   ${tag(delta==null?"Puan farkı yok":(delta>0?"+":"")+score(delta)+" puan",delta<0?"red":delta>0?"green":"")}</div>
   <p>Eklenen servisler · ${services(b,a)}<br>Çıkarılan servisler · ${services(a,b)}</p>
   ${changes("Eklenen bağlantılar",d.added)}${changes("Çıkarılan bağlantılar",d.removed)}${changes("Kural durumu değişen bağlantılar",d.changed)}
   <details class="detail space"><summary>Git commit’leri</summary>${Object.entries(b.commits).map(([repo,ref])=>`<p>${escape(repo)} · <code>${escape(a.commits[repo])} → ${escape(ref)}</code></p>`).join("")}</details>`;
 }
 function release(){
   const index=+to.value,v=versions[index],h=v.health;
   from.innerHTML=versions.map((p,i)=>i===index?"":`<option value="${i}">${escape(p.label)}</option>`).join("");
   from.value=String(index===0?1:index-1);
   document.querySelectorAll("[data-version]").forEach(btn=>btn.setAttribute("aria-pressed",String(+btn.dataset.version===index)));
   compare();
   $("#twinHealth").innerHTML=`<div class="metrics">${metric("Bağımlılık uyumu",score(h.score),h.noncompliant+" uyumsuz bağlantı")}
   ${metric("Döngüdeki servisler",h.cyclicServices,h.services+" servis içinde")}
   ${metric("Sahiplik",h.owned+" / "+h.services,"Takımı bilinen servisler")}
   ${metric("Çözümlenemeyenler",h.unresolvedTopics+h.unresolvedReferences,h.unresolvedTopics+" konu · "+h.unresolvedReferences+" başvuru")}</div>`;
   $("#twinRanking").innerHTML=v.ranking.map((row,i)=>`<button class="twin-rank" data-rank="${i}"><b>${escape(row.service)}</b>
    ${tag(row.reachable+" servis")}<small>${row.direct} doğrudan · ${row.critical} kritik · ${row.teams} takım</small></button>`).join("")||empty("Servis bulunamadı.");
   service.innerHTML=v.ranking.map(row=>`<option>${escape(row.service)}</option>`).join("");
   selectService();
 }
 $("#twinRanking").onclick=e=>{
   const btn=e.target.closest("[data-rank]");
   if(btn){service.selectedIndex=+btn.dataset.rank;selectService();}
 };
 document.querySelectorAll("[data-version]").forEach(btn=>btn.onclick=()=>{
   const i=+btn.dataset.version;
   to.value=String(i);release();
 });
 from.onchange=compare;to.onchange=release;service.onchange=selectService;operation.onchange=scenario;
 to.value=String(versions.length-1);
 release();
}
