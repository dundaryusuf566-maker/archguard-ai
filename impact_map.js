// Impact map of one report (archguard.py --html-out). impact_map.py puts ui_i18n.js and this file into
// impact_map.html.
const $=id=>document.getElementById(id);
const {report,views,catalog}=JSON.parse($("data").textContent);
const viewport=$("viewport"), stage=$("stage"), selector=$("service");
setupPreferences($("lang"),$("theme"));
document.title="ArchGuard AI · "+T("Etki haritası");
function add(parent,tag,text,cls=""){
  const el=document.createElement(tag);
  el.className=cls; el.textContent=text; parent.append(el); return el;
}
function metric(value,label){
  const block=add($("metrics"),"div","");
  add(block,"strong",value); add(block,"span",label);
}
const role=n=>n.degree===0?"source":n.degree===1?"direct":"indirect";
const title=n=>n.degree===0?T("Kaynak"):n.degree===1?T("Doğrudan"):T("Olası · {0}. derece", n.degree);
const issue=add($("subtitle"),"select","");
if(report.alerts){
  const panel=$("alerts"), plan=report.alerts;
  panel.hidden=false;
  add(panel,"summary",T("Jira etki uyarıları · {0} takım · Önizleme", plan.teams.length));
  add(panel,"p",T("Bu rapor Jira’ya kayıt göndermez. P1 en yüksek inceleme önceliğidir."),"muted");
  for(const team of plan.teams){
    const card=add(panel,"article","");
    add(card,"strong",team.risk+" · "+(team.team||T("Takım bilinmiyor"))+" · "+team.priority+"/100");
    for(const row of team.services)add(card,"p",row.service+" · "+row.evidence.join(" / "));
    if(!team.teamAri)add(card,"p",T("Takım kimliği eksik. Gönderim kapalı."),"muted");
  }
  if(plan.unassessed.length)add(panel,"p",T("Etki belirlenemedi · {0}", plan.unassessed.join(", ")));
}
if(report.architecture){
  const {before,after,introduced,resolved,existing}=report.architecture;
  const panel=$("architecture");
  panel.hidden=false;
  const row=add(panel,"div","","row between");
  add(row,"h2",T("Mimari uyum · Servis bağımlılıkları"));
  const score=s=>s.score===null?T("Ölçülemedi"):s.score+"/100";
  add(row,"strong",(before?score(before)+" → ":"")+score(after));
  add(panel,"p",T("{0} bağlantı · {1} uyumsuz", after.dependencies, after.noncompliant)+
    (before?" · "+T("{0} yeni ihlal · {1} mevcut · {2} çözüldü", introduced.length, existing, resolved.length):""),"muted");
  const labels={layer:T("Katman ihlali"),forbidden:T("Yasaklı bağımlılık"),cycle:T("Döngü"),unmapped:T("Tanımsız servis")};
  const kinds={event:T("Olay"),import:"Import",http:"HTTP"};
  const locationOf=s=>s.file+":"+s.line;
  const proof=e=>e.caller?locationOf(e.caller):locationOf(e.subscriber)+" → "+locationOf(e.publisher);
  const dbs=after.databases||[], edges=after.edges||[];
  const services=[...new Set([...edges.flatMap(e=>[e.consumer,e.provider]),...dbs.flatMap(d=>d.services)])].sort();
  if(services.length){
    const network=add(panel,"div","");
    network.id="relations";
    const controls=add(network,"div","","row between");
    add(controls,"h3",T("Bağımlılık grafiği"));
    const picker=add(controls,"select","");
    picker.setAttribute("aria-label",T("Bağımlılıkları gösterilecek servis"));
    services.forEach(s=>picker.add(new Option(s,s)));
    const columns=add(network,"div","","columns");
    const storage=add(network,"div","");
    function focusService(service){
      picker.value=service;
      columns.replaceChildren();storage.replaceChildren();
      function side(incoming){
        const group=add(columns,"div","");
        add(group,"h3",incoming?T("Bu servise bağlı"):T("Bu servisin kullandığı"));
        const list=edges.filter(e=>(incoming?e.provider:e.consumer)===service);
        if(!list.length)add(group,"span",T("Bağlantı bulunamadı"),"muted");
        for(const edge of list){
          const peer=incoming?edge.consumer:edge.provider;
          const btn=add(group,"button",incoming?peer+" →":"→ "+peer,edge.rules.length?"alert":"");
          add(btn,"span",kinds[edge.kind]+(edge.rules.length?" · "+edge.rules.map(r=>labels[r]).join(", "):""));
          btn.onclick=()=>focusService(peer);
          add(group,"code",edge.target+" · "+edge.evidence.map(proof).join(" / "),"site");
        }
      }
      side(true);
      add(columns,"div",service,"focus");
      side(false);
      for(const db of dbs.filter(d=>d.services.includes(service))){
        add(storage,"h3",db.services.length>1?"Ortak PostgreSQL":"PostgreSQL");
        add(storage,"b",db.resource);
        for(const s of db.evidence)add(storage,"code",s.service+" · "+locationOf(s),"site");
      }
    }
    picker.onchange=()=>focusService(picker.value);
    focusService(services[0]);
  }
  function showGroup(name,items,open){
    if(!items.length)return;
    const group=add(panel,"details","");
    group.open=open;
    add(group,"summary",name+" ("+items.length+")");
    for(const item of items){
      add(group,"p",labels[item.rule]+" · "+item.path.join(" → ")+" · "+item.layers.map(x=>x??"?").join(" → "));
      for(const evidence of item.evidence){
        add(group,"code",(kinds[item.kind]||T("Olay"))+" · "+item.topic+" · "+proof(evidence),"site");
      }
    }
  }
  if(before){
    const key=v=>JSON.stringify([v.rule,v.consumer,v.provider,v.kind,v.topic]);
    const fresh=new Set(introduced.map(key));
    showGroup(T("Yeni ihlaller"),introduced,true);
    showGroup(T("Devam eden ihlaller"),after.violations.filter(v=>!fresh.has(key(v))),false);
    showGroup(T("Çözülen ihlaller"),resolved,false);
  }else showGroup(T("İhlaller"),after.violations,true);
  if(after.unresolvedTopics.length)add(panel,"p",T("Yayımcısı bulunamadığı için puana dahil edilmeyenler · {0}", after.unresolvedTopics.join(", ")),"muted");
  if(after.unresolvedReferences?.length){
    const group=add(panel,"details","");
    add(group,"summary",T("Çözümlenemeyen başvurular ({0})", after.unresolvedReferences.length));
    for(const ref of after.unresolvedReferences)add(group,"code",ref.kind+" · "+locationOf(ref),"site");
  }
}
issue.id="issue"; issue.setAttribute("aria-label",T("Bulgu seç"));
report.findings.forEach((f,i)=>issue.add(new Option(f.contract.replace(/^urn:archguard:/,"")+" · "+(f.field??T("Sözleşme"))+(f.change&&!f.protocol?" · "+changeLabel(f.change):""),i)));
issue.hidden=!report.findings.length;
const change=add($("subtitle"),"span","","direct tag");
const rule=add($("subtitle"),"span","");
let nodes,edges,finding,selected,width,height,scale=1,links;
const byName=(name,source=false)=>nodes.find(n=>n.service===name&&(n.degree===0)===source);
function draw(index){
  finding=report.findings[index];
  const fix=finding?.repair;
  $("repair").hidden=!fix;
  if(fix){
    $("repair-text").textContent=fix.manual ||
      fix.field+" · "+(fix.restore?T("Kaldırıldı"):T("İsteğe bağlı"))+" → "+T("Zorunlu ({0})", fix.type);
    $("repair-note").textContent=fix.manual?T("Otomatik değişiklik önerilmedi."):
      (fix.restore?T("Yayımlanmış tanımı geri yükleyin. "):T("Mevcut tanımı koruyun. "))+
      T("Alanı required listesine ekleyin. Dosya değişmedi. Önizleme için repair.py kullanın.");
  }
  nodes=views[index]||[];
  edges=finding?.impact?.edges||[];
  $("metrics").replaceChildren();
  change.hidden=!finding;
  change.textContent=finding?.protocol?finding.change:({removed:T("Alan kaldırıldı"),optional:T("Alan isteğe bağlı"),deleted:T("Sözleşme silindi")})[finding?.change]||"";
  rule.textContent=finding?.rule||"";
  const decision=finding?.decision;
  if(decision){
    const source=decision.source==="confluence"?"Confluence":
      decision.source==="synced"?T("Confluence yerel kopyası"):T("Yerel karar");
    rule.textContent+=" · "+source+(decision.version?" v"+decision.version:"");
  }
  $("empty").hidden=!!nodes.length;
  $("grid").hidden=$("note").hidden=!nodes.length;
  if(!nodes.length){
    $("empty").firstElementChild.textContent=finding?T("Servis etkisi belirlenemedi"):T("Sözleşme ihlali bulunamadı");
    $("empty").lastElementChild.textContent=finding?T("Bu bulgu için bağlantı kanıtı yok. {0}", finding.path):T("Sözleşme denetiminde haritalanacak bir bulgu yok.");
    return;
  }
  const affected=nodes.filter(n=>n.degree);
  metric(affected.length,T("Etkilenen servis"));
  metric(affected.filter(n=>n.degree===1).length,T("Doğrudan"));
  metric(affected.filter(n=>n.degree>1).length,T("Olası dolaylı"));
  metric(catalog?new Set(affected.map(n=>n.team).filter(Boolean)).size:"—",T("Bilinen ekip"));
  const levels=new Map();
  for(const n of nodes){
    if(!levels.has(n.degree)) levels.set(n.degree,[]);
    levels.get(n.degree).push(n);
  }
  width=Math.max(...Array.from(levels.values(),a=>a.length))*210+16;
  height=levels.size*104+8;
  stage.style.width=width+"px"; stage.style.height=height+"px";
  stage.replaceChildren(); selector.replaceChildren();
  const ns="http://www.w3.org/2000/svg";
  const wires=document.createElementNS(ns,"svg");
  wires.id="wires"; wires.setAttribute("width",width); wires.setAttribute("height",height);
  stage.append(wires);
  const sorted=[...levels.keys()].sort((a,b)=>a-b);
  sorted.forEach((degree,row)=>{
    const group=levels.get(degree);
    group.forEach((n,i)=>{
      n.x=width/2+(i-(group.length-1)/2)*210; n.y=row*104+56;
      const btn=n.btn=add(stage,"button","","node "+role(n));
      btn.style.left=n.x-91+"px"; btn.style.top=n.y-33+"px";
      btn.title=n.service+" · "+title(n);
      btn.setAttribute("aria-label",btn.title);
      add(btn,"span",degree?degree+"°":"↗","badge");
      const copy=add(btn,"span","","copy");
      add(copy,"strong",n.service);add(copy,"small",n.team||T("Ekip bilinmiyor"));
      btn.onclick=()=>select(n);
      selector.add(new Option(n.service+" · "+(degree?degree+"°":T("Kaynak")),nodes.indexOf(n)));
    });
  });
  links=[];
  for(const {publisher,subscriber} of edges){
    const target=byName(subscriber.service);
    const source=byName(publisher.service,target?.degree===1);
    if(!target||!source) continue;
    const x=source.x,y=source.y+33,X=target.x,Y=target.y-33,m=(y+Y)/2;
    const path=document.createElementNS(ns,"path");
    path.setAttribute("d","M"+x+" "+y+" C"+x+" "+m+" "+X+" "+m+" "+X+" "+(Y-4));
    path.setAttribute("fill","none");path.setAttribute("stroke-width",2);
    if(target.degree>1) path.setAttribute("stroke-dasharray","5 3");
    const arrow=document.createElementNS(ns,"path");
    arrow.setAttribute("d","M"+X+" "+Y+" l-5 -7 h10 z");
    wires.append(path,arrow); links.push({path,arrow,source,target});
  }
  fit(); select(affected.find(n=>n.degree===1)||nodes[0]);
}
function site(label,hit){
  const el=add($("evidence"),"code",hit.file.replaceAll("\\","/")+":"+hit.line,"site");
  const b=document.createElement("b");b.textContent=label;el.prepend(b);
}
function select(n){
  selected=n;
  selector.value=nodes.indexOf(n);
  const chain=n.degree>1?finding.impact.potential[n.service].map(s=>byName(s)):[n];
  const sources=links.filter(l=>l.target===chain[0]).map(l=>l.source);
  const active=new Set([...sources,...chain]);
  for(const item of nodes) item.btn.setAttribute("aria-pressed",String(item===n));
  for(const l of links){
    const on=n.degree===0?l.source===n:active.has(l.source)&&active.has(l.target);
    l.path.style.stroke=l.arrow.style.fill=on?"var(--wire-on)":"var(--wire-off)";  // i18n: data
  }
  $("name").textContent=n.service;
  $("kind").className="tag "+role(n); $("kind").textContent=title(n);
  const level=({critical:T("Kritik"),important:T("Önemli"),standard:T("Standart")})[n.criticality]||T("Kritiklik bilinmiyor");
  $("team").textContent=(n.team||T("Ekip bilinmiyor"))+" · "+level;
  $("score").hidden=!catalog||!n.degree;
  if(n.degree){
    $("priority").textContent=n.score+"/100"; $("fill").style.width=n.score+"%";
    $("formula").textContent=(n.team?T("{0} yakınlık + {1} kritiklik", n.points.distance, n.points.criticality):T("{0} yakınlık + {1} varsayılan kritiklik", n.points.distance, n.points.criticality));
  }
  const trail=$("path"); trail.replaceChildren();
  function crumb(item){add(trail,"button",item.service).onclick=()=>{select(item);center()}}
  [...new Set(sources)].forEach((item,i)=>{if(i)add(trail,"span","+");crumb(item)});
  chain.forEach((item,i)=>{if(i||sources.length)add(trail,"span","→","muted");crumb(item)});
  const evidence=$("evidence");evidence.replaceChildren();
  if(n.degree===1) for(const hit of finding.consumers.filter(h=>h.service===n.service)) site(finding.protocol?T("API çağrısı"):T("{0} alanı okunuyor", finding.field),hit);
  const related=edges.filter(e=>n.degree?e.subscriber.service===n.service:e.publisher.service===n.service);
  for(const {publisher,subscriber} of related){
    add(evidence,"p",publisher.topic.replace(/^urn:archguard:/,""),"event");
    site(publisher.service+(finding.protocol?T(" · Sağlayıcı"):T(" · Yayım")),publisher);
    site(subscriber.service+(finding.protocol?T(" · İstemci"):T(" · Abonelik")),subscriber);
  }
  if(!n.degree&&!related.length) for(const hit of finding.producers.filter(h=>h.service===n.service)) site(T("Yayım"),hit);
  evidence.scrollTop=0;
}
function center(){
  viewport.scrollLeft=selected.x*scale-viewport.clientWidth/2;
  viewport.scrollTop=selected.y*scale-viewport.clientHeight/2;
}
function resize(value){
  scale=Math.min(2,Math.max(.25,value));
  $("extent").style.width=width*scale+"px"; $("extent").style.height=height*scale+"px";
  stage.style.transform="scale("+scale+")";
  $("zoom").textContent=(LANG==="tr"?"%":"")+Math.round(100*scale)+(LANG==="tr"?"":"%");
  $("minus").disabled=scale<=.25; $("plus").disabled=scale>=2;
}
function fit(){resize(Math.min(1,viewport.clientWidth/width,viewport.clientHeight/height))}
$("minus").onclick=()=>{resize(scale-.15);center()};
$("plus").onclick=()=>{resize(scale+.15);center()};
$("fit").onclick=()=>{fit();center()};
selector.onchange=()=>{select(nodes[selector.value]);center()};
issue.onchange=()=>draw(Number(issue.value));
$("download").onclick=()=>{
  const a=document.createElement("a");
  a.href=URL.createObjectURL(new Blob([JSON.stringify(report,null,2)],{type:"application/json"}));
  a.download="archguard.json";a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000);
};
draw(0);
window.addEventListener("resize",()=>{if(nodes.length){fit();center()}});
