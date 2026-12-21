// A candidate changes exactly one dependency site. All other sites keep their identity.
function recommendationPlan(report,policy){
 const {after,edges}=report;
 const blocked=reason=>({reason,items:[]});
 if(!after||after.dependencies!==edges.length||
    edges.some(e=>!Array.isArray(e.rules)||typeof e.kind!=="string"||typeof e.target!=="string")){
   return blocked(T("Bağlantıları ve kuralları içeren eksiksiz bir mimari rapor gerekli."));
 }
 if(!after.violations.length&&!edges.some(e=>e.rules.length)){
   return blocked(T("Bu grafikte mimari ihlal bulunmadı."));
 }
 if(!policy)return blocked(T("Alternatifleri doğrulamak için paneli analizdeki --architecture dosyasıyla üretin."));
 const before=inspectScenario(edges,policy);
 const key=(e,rule)=>JSON.stringify([e.consumer,e.provider,e.kind,e.target,rule]);
 const expected=new Set(edges.flatMap(e=>e.rules.map(r=>key(e,r))));
 if(before.score!==after.score||before.bad!==after.noncompliant||
   before.violations.size!==expected.size||[...expected].some(k=>!before.violations.has(k))){
   return blocked(T("Rapor ile politika aynı ihlalleri üretmedi. Puan tahmini için aynı politikayla yeniden analiz edin."));
 }
 const used=new Set([...Object.keys(policy.layers),...report.nodes]);
 const priorities=new Map();
 for(const team of report.teams??[]){
   for(const s of team.services){
     if(Number.isFinite(s.score))priorities.set(s.service,s.score);
   }
 }
 const items=[],manual=[];
 for(const [index,edge] of edges.entries()){
   if(!edge.rules.length)continue;
   const {consumer,provider,kind,rules}=edge;
   const affected=[...downstreamDistances(consumer,edges).keys()];
   const causes=rules.map(rule=>before.violations.get(key(edge,rule)));
   const item={index,edge,affected,causes,priority:priorities.get(consumer),options:[]};
   function consider(type,replacement,layer){
     const option={type,replacement,layer,index};
     const trial=evaluateChanges(edges,policy,before,[option]);
     if(trial.introduced.length||trial.after.bad>=before.bad)return;
     item.options.push({...option,score:trial.after.score,resolved:trial.resolved});
   }
   if(!rules.includes("unmapped")){
     const from=policy.layers[consumer];
     const allowed=policy.allows[from];
     if(allowed.length){
       const layer=allowed.includes(from)?from:allowed[0];
       let component=`${consumer}-${provider}-contract`;
       while(used.has(component))component+="-new";
       used.add(component);
       consider("extract",{consumer,provider:component,kind,target:component},layer);
     }
     // Only for commands where asynchronous execution is acceptable.
     if(kind==="http"&&!rules.includes("forbidden")&&
        !edges.some(e=>e.provider===consumer&&e.consumer===provider&&e.kind==="event")){
       consider("event",{consumer:provider,provider:consumer,kind:"event",target:`${consumer}-${provider}-requested`});
     }
   }
   if(!item.options.length){manual.push(item);continue;}
   item.options.sort((a,b)=>b.score-a.score||b.resolved.length-a.resolved.length);
   items.push(item);
 }
 items.sort((a,b)=>b.options[0].score-a.options[0].score||
   (b.priority??-1)-(a.priority??-1)||
   b.options[0].resolved.length-a.options[0].resolved.length||
   a.affected.length-b.affected.length||a.index-b.index);
 return {items,manual,before};
}

function evaluateChanges(edges,policy,before,options){
 const layers={...policy.layers},next=edges.slice();
 for(const {index,replacement,layer} of options){
   next[index]=replacement;
   if(layer)layers[replacement.provider]=layer;
 }
 const after=inspectScenario(next,{...policy,layers});
 const delta=(left,right)=>[...left].filter(([k])=>!right.has(k)).map(([,v])=>v);
 return {after,resolved:delta(before.violations,after.violations),
   introduced:delta(after.violations,before.violations)};
}

function adviceCause(item,policy){
 const {consumer,provider}=item.edge;
 return item.causes.map(v=>{
   switch(v.rule){
     case "cycle":return `${T("Döngü · {0}", v.path.join(" → "))}`;
     case "forbidden":return `${T("Politika {0} → {1} bağlantısını açıkça yasaklıyor.", consumer, provider)}`;
     case "layer":return `${T("{0} katmanı {1} katmanına erişemiyor. İzinli katmanlar · {2}", policy.layers[consumer], policy.layers[provider], policy.allows[policy.layers[consumer]].join(", ")||T("yok"))}`;
     case "unmapped":return T("Servis katmanı tanımlı değil. Önce politika eşlemesini tamamlayın.");
     default:return v.rule;
   }
 }).map(empty).join("");
}

function adviceText(option,edge){
 if(option.type==="event")return `${T("{0} bir istek olayı yayımlasın, {1} abone olsun. Yalnızca eşzamanlı yanıt gerektirmeyen işlemlerde değerlendirin. Tekrar işleme, hata yönetimi ve teslim garantilerini test edin.", edge.consumer, edge.provider)}`;
 const work=new Map([["event",T("Olayın üretim sorumluluğunu")],["import",T("Ortak türleri veya saf işlevleri")],["http",T("Gerekli işlevi ve arayüzü")]]);
 return `${T("{0} {1} katmanında yeni ve bağımsız bir bileşene taşıyın. Bu ad örnektir. Bileşenin eski sağlayıcıya veya başka servislere bağımlı olmadığı varsayılır. Veri sahipliği ve sözleşme uyumunu doğrulayın.", work.get(edge.kind)??T("Gerekli davranışı"), option.layer)}`;
}
function adviceView(){
 const contracts=m.data.findings.map((f,i)=>{
   const issue=m.issues[i];
   return `<section><div class="bar"><h2>${escape(issue.title)}</h2>${tag(issue.label,"red")}</div>
     <p class="space">${escape(issue.detail)}</p><b>${escape(issue.suggestion)}</b>
     <div class="bar space"><small>${T("Sözleşme düzeltmesi bağımlılık puanını değiştirmez.")}</small>
     <button data-issue="${i}">${T("Kanıt ve karar")}</button></div></section>`;
 }).join("");
 return `<section class="adviceIntro"><div class="bar"><h2>${T("Öncelikli düzeltmeler")}</h2>${tag(T("Yerel tasarım önerileri"))}</div>
 <p class="space">${T("Sıralamada önce puan kazanımı, eşitlikte tüketicinin risk önceliği, giderilen ihlal sayısı ve son olarak daha dar etki alanı kullanılır. Her tahmin özgün rapora göre hesaplanır.")}</p>
 <p>${T("Öneriler grafik üzerinde denenir. İşlevsel eşdeğerliği ve yeni bileşen varsayımlarını kodda doğrulayın. Seçimler kodu ve raporu değiştirmez.")}</p></section>
 <div id="recommendations"></div>${contracts}`;
}

function mountAdvice(){
 const root=$("#recommendations");
 const policy=current.policy;
 const plan=recommendationPlan(m,policy);
 if(plan.reason){
   root.innerHTML=`<section>${empty(plan.reason)}
     ${reports.some(r=>r!==current&&r.data.architecture?.after?.violations?.length)?
       T("<small>Mimari öneriler için rapor listesinden ihlal içeren bir analiz seçin.<\/small>"):""}</section>`;
   return;
 }
 const {before,items,manual}=plan;
 const owners=new Map([...Object.entries(current.teams??{}),...m.owners]);
 const fmt=n=>n.toLocaleString(LOCALE,{maximumFractionDigits:2});
 const gain=n=>fmt(Number((n-before.score).toFixed(2)));
 const title=e=>`${e.consumer} → ${e.provider}`;
 const summary=v=>`<div class="space">${tag(labels.get(v.rule)??v.rule)} ${escape(v.path.join(" → "))} · ${escape(v.kind)} · ${escape(v.target)}</div>`;
 const scope=(item,option)=>{
   const impacted=new Set(item.affected);
   if(option.type==="event")impacted.add(item.edge.provider);
   const names=[...impacted];
   const teams=[...new Set(names.map(s=>owners.get(s)??T("Takım bilinmiyor")))];
   return `<p class="space">${T("Olası etki · {0} mevcut servis · {1}", names.length, teams.map(escape).join(", "))}</p>
   <small>${T("{0} · Mevcut sağlayıcının sahibi {1}", names.map(escape).join(" · "), escape(owners.get(item.edge.provider)??"bilinmiyor"))}</small>`;
 };
 function details(item,option){
   return `<div class="proposal"><div class="bar"><b>${escape(title(option.replacement))} · ${escape(option.replacement.kind)}</b>${tag(`Uyum ${fmt(before.score)} → ${fmt(option.score)}`,"green")}</div>
   ${empty(adviceText(option,item.edge))}</div>
   ${scope(item,option)}
   <details><summary>${T("Giderilebilecek ihlaller ({0})", option.resolved.length)}</summary>${option.resolved.map(summary).join("")}</details>
   <details><summary>${T("Kaynak kanıtları")}</summary>${evidence(item.edge.evidence??[])}</details>`;
 }
 const opted=new Map();
 root.innerHTML=`${items.length?'<section id="selection" aria-live="polite"></section>':""}`+
 items.map((item,i)=>{
   const e=item.edge;
   return `<section class="advice"><div class="bar"><h2>${i+1}. ${escape(title(e))}</h2>
   ${tag(`${e.kind} · ${e.target}`)}${item.priority===undefined?"":tag(`${T("Tüketici önceliği {0}/100", item.priority)}`,"amber")}</div>
   <div class="cause">${adviceCause(item,policy)}</div>
   <div class="bar"><select aria-label="${T("{0}. tasarım seçeneği", i+1)}" data-option="${i}">
   ${item.options.map((o,j)=>`<option value="${j}">${T("{0} · +{1} puan", o.type==="event"?T("İstek olayına geç"):T("Bağımsız bileşene ayır"), gain(o.score))}</option>`).join("")}
   </select><label><input type="checkbox" data-pick="${i}"> ${T("Birlikte değerlendir")}</label></div>
   <div id="option-${i}">${details(item,item.options[0])}</div></section>`;
 }).join("")+
 manual.map(item=>`<section><h2>${escape(title(item.edge))}</h2>${adviceCause(item,policy)}
 ${empty(T("Yeni ihlal oluşturmadan iyileşme sağlayan bir seçenek doğrulanamadı. Elle inceleyin."))}</section>`).join("");
 if(!items.length)return;
 function update(){
   const target=$("#selection");
   if(!opted.size){
     target.innerHTML=`<b>${T("{0} bağlantı için öneri · Mevcut puan {1} / 100", items.length, fmt(before.score))}</b>
     <p>${T("Birden fazla değişikliğin toplam etkisini görmek için kutuları işaretleyin. Kazanımlar çakışabilir.")}</p>`;
     return;
   }
   const result=evaluateChanges(m.edges,policy,before,[...opted.values()]);
   target.innerHTML=`<div class="bar"><h2>${T("{0} değişiklik · {1} → {2} / 100", opted.size, fmt(before.score), fmt(result.after.score))}</h2>
   <button id="unpick">${T("Seçimi temizle")}</button></div>
   ${result.introduced.length?tag(T("Birleşik plan yeni ihlal üretiyor"),"red"):tag(T("Yeni ihlal saptanmadı"),"green")}
   <p class="space">${T("{0} giderilen · {1} yeni · {2} sonuçtaki ihlal", result.resolved.length, result.introduced.length, result.after.violations.size)}</p>
   ${result.introduced.map(summary).join("")}`;
   $("#unpick").onclick=()=>{
     opted.clear();
     root.querySelectorAll("[data-pick]").forEach(b=>b.checked=false);
     update();
   };
 }
 root.onchange=e=>{
   const i=Number(e.target.dataset.pick??e.target.dataset.option);
   if(!Number.isInteger(i))return;
   const item=items[i],option=item.options[$("#recommendations [data-option='"+i+"']").selectedIndex];
   if(e.target.dataset.option!=null)$("#option-"+i).innerHTML=details(item,option);
   if($("#recommendations [data-pick='"+i+"']").checked)opted.set(i,option);
   else opted.delete(i);
   update();
 };
 update();
}
