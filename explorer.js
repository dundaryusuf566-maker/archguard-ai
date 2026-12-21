// Static dependency arrows point to providers. Impact travels the other way.
function downstreamDistances(source, edges) {
 const children=new Map();
 for(const {provider,consumer} of edges){
   if(!children.has(provider))children.set(provider,[]);
   children.get(provider).push(consumer);
 }
 const distances=new Map([[source,0]]), queue=[source];
 for(let i=0;i<queue.length;i++){
   for(const next of children.get(queue[i])??[]){
     if(distances.has(next))continue;
     distances.set(next,distances.get(queue[i])+1);
     queue.push(next);
   }
 }
 return distances;
}

function serviceIssues(report){
 const result=new Map();
 function add(s,index){
   if(!s)return;
   if(!result.has(s))result.set(s,new Set());
   result.get(s).add(index);
 }
 report.data.findings.forEach((f,i)=>{
   for(const key of ["producers","consumers"]){
     if(Array.isArray(f[key]))for(const ref of f[key])add(ref?.service,i);
   }
   if(Array.isArray(f.impact?.direct))for(const s of f.impact.direct)add(s,i);
 });
 report.after?.violations.forEach((v,i)=>add(v.consumer,report.data.findings.length+i));
 return result;
}

function mapTools(){
 return `<div class="row actions tools">
 <button id="minus" aria-label="${T("Uzaklaştır")}">−</button><output id="scale"></output>
 <button id="plus" aria-label="${T("Yakınlaştır")}">+</button><button id="fit">${T("Sığdır")}</button>
 <button id="heat" aria-pressed="false">${T("Risk yoğunluğu")}</button>
 <button id="expand">⛶ ${T("Tam ekran")}</button></div>`;
}

let sizing;
function mountExplorer(){
 sizing?.disconnect();
 const space=$("#workspace");
 if(!space)return;
 const canvas=space.querySelector(".canvas"), map=space.querySelector(".map");
 const buttons=[...map.querySelectorAll(".node")], links=map.querySelectorAll("[data-provider]");
 const detail=$("#side"), risks=serviceIssues(m);
 let x=0,y=0,z=1,drag=null,selected=null;
 canvas.tabIndex=0;
 canvas.setAttribute("aria-label",T("Servis haritası. Ok tuşlarıyla kaydırın, artı ve eksi tuşlarıyla ölçekleyin."));
 map.style.width="900px";
 for(const b of buttons){
   const count=risks.get(m.nodes[b.dataset.node])?.size??0;
   b.dataset.risk=Math.min(3,count);
   b.insertAdjacentHTML("beforeend",`<span class="badge">${count}</span>`);
 }
 function draw(){
   map.style.transform=`translate(${x}px,${y}px) scale(${z})`;
   $("#scale").textContent=Math.round(z*100)+"%";
 }
 function fit(readable=false){
   if(!canvas.clientWidth||!canvas.clientHeight)return;
   const scale=Math.min(1.35,canvas.clientWidth/map.offsetWidth,canvas.clientHeight/map.offsetHeight);
   z=readable?Math.max(.8,scale):scale;
   x=Math.max(0,(canvas.clientWidth-map.offsetWidth*z)/2);
   y=Math.max(0,(canvas.clientHeight-map.offsetHeight*z)/2);
   draw();
 }
 canvas.onfocusin=e=>{
   if(!e.target.matches(".node:focus-visible"))return;
   const b=e.target;
   z=Math.max(.8,z);
   canvas.scrollLeft=canvas.scrollTop=0;
   x=canvas.clientWidth/2-b.offsetLeft*z;
   y=canvas.clientHeight/2-b.offsetTop*z;
   draw();
 };
 function zoom(factor,cx=canvas.clientWidth/2,cy=canvas.clientHeight/2){
   const next=Math.max(Math.min(.2,z),Math.min(4,z*factor));
   x=cx+(x-cx)*next/z;
   y=cy+(y-cy)*next/z;
   z=next;
   draw();
 }
 $("#fit").onclick=()=>fit();
 $("#plus").onclick=()=>zoom(1.25);
 $("#minus").onclick=()=>zoom(.8);
 canvas.addEventListener("wheel",e=>{
   if(e.ctrlKey||e.metaKey||!e.deltaY)return;
   e.preventDefault();
   const rect=canvas.getBoundingClientRect();
   zoom(e.deltaY<0?1.15:1/1.15,e.clientX-rect.left,e.clientY-rect.top);
 },{passive:false});
 canvas.onpointerdown=e=>{
   if(e.button!==0||e.target.closest("button"))return;
   try{canvas.setPointerCapture(e.pointerId);}
   catch{ /* A released pointer may no longer be available for capture. */ }
   drag={id:e.pointerId,dx:e.clientX-x,dy:e.clientY-y};
   canvas.classList.add("moving");
 };
 canvas.onpointermove=e=>{
   if(!drag||drag.id!==e.pointerId)return;
   x=e.clientX-drag.dx;y=e.clientY-drag.dy;
   draw();
 };
 canvas.onlostpointercapture=canvas.onpointercancel=canvas.onpointerup=()=>{
   drag=null;canvas.classList.remove("moving");
 };
 canvas.onkeydown=e=>{
   if(e.key==="+"||e.key==="=")zoom(1.25);
   else if(e.key==="-")zoom(.8);
   else if(e.key==="ArrowLeft")x+=40;
   else if(e.key==="ArrowRight")x-=40;
   else if(e.key==="ArrowUp")y+=40;
   else if(e.key==="ArrowDown")y-=40;
   else if(e.key==="Home")fit();
   else return;
   e.preventDefault();draw();
 };
 $("#heat").onclick=e=>{
   const active=space.classList.toggle("heat");
   e.currentTarget.setAttribute("aria-pressed",active);
 };
 function select(s){
   selected=s;
   const dist=s==null?new Map():downstreamDistances(s,m.edges);
   let visible=0;
   for(const b of buttons){
     const name=m.nodes[b.dataset.node],step=dist.get(name);
     if(step>0)visible++;
     b.classList.toggle("chosen",step===0);
     b.classList.toggle("direct",step===1);
     b.classList.toggle("indirect",step>1);
     b.classList.toggle("faint",s!=null&&step==null);
     b.setAttribute("aria-pressed",step===0);
   }
   for(const path of links){
     const active=s!=null&&dist.has(m.nodes[path.dataset.provider])&&dist.has(m.nodes[path.dataset.consumer]);
     path.classList.toggle("faint",s!=null&&!active);
     path.classList.toggle("lit",active);
   }
   if(s==null){
     detail.innerHTML=`<h3>${T("Servis ayrıntıları")}</h3><p class="space">${T("Olası etki alanını görmek için bir servis seçin.")}</p>
     <p>${T("Haritayı boş alandan sürükleyin. Fare tekerleğiyle yakınlaştırın. Görünümü ortalamak için Sığdır’a basın.")}</p>`;
     return;
   }
   const entries=[...dist].slice(1);
   const direct=entries.filter(([,d])=>d===1).length;
   const items=[...(risks.get(s)??[])];
   detail.innerHTML=`<div class="bar"><h2>${escape(s)}</h2><button id="clear" aria-label="${T("Seçimi kaldır")}">✕</button></div>
   <p>${escape(m.owners.get(s)??T("Takım bilgisi yok"))} ${m.languages.has(s)?tag(m.languages.get(s)):""}</p>
   <h3 class="space">${T("Olası etki alanı")}</h3>
   <div class="row actions">${tag(`${T("{0} doğrudan", direct)}`,"green")}${tag(`${T("{0} dolaylı", entries.length-direct)}`)}</div>
   <p class="space">${T("Tüm rapordaki bağımlılıklar esas alınır. {0}", entries.length>visible?T("{0} servis filtre dışında.", entries.length-visible):"")}</p>
   ${entries.map(([name,d])=>`<div class="bar step"><b>${escape(name)}</b>${tag(`${T("{0} adım", d)}`,d===1?"green":"")}</div>`).join("")}
   <h3 class="space">${T("İlişkili bulgular ({0})", items.length)}</h3>
   ${items.map(i=>`<details><summary>${escape(m.issues[i].label)} · ${escape(m.issues[i].title)}</summary>${empty(m.issues[i].suggestion)}</details>`).join("")}
   <h3 class="space">${T("Bağlantılar ve kanıtlar")}</h3>${connections(s)}`;
   detail.scrollTop=0;
   $("#clear").onclick=()=>select(null);
 }
 for(const b of buttons)b.onclick=e=>{
   e.stopPropagation();
   const s=m.nodes[b.dataset.node];
   select(s===selected?null:s);
 };
 select(null);
 const expand=$("#expand");
 function toggle(active){
   space.classList.toggle("expanded",active);
   expand.textContent=active?T("Tam ekrandan çık"):"⛶ "+T("Tam ekran");
   fit();
 }
 expand.onclick=async()=>{
   if(document.fullscreenElement===space){await document.exitFullscreen();return;}
   if(space.classList.contains("expanded")){toggle(false);return;}
   toggle(true);
   try{await space.requestFullscreen?.();}catch{/* Keep the viewport-sized fallback. */}
 };
 space.onfullscreenchange=()=>toggle(document.fullscreenElement===space);
 sizing=new ResizeObserver(()=>{if(space.isConnected)fit(true);});
 sizing.observe(canvas);
 space.onkeydown=e=>{
   if(e.key==="Escape"&&!document.fullscreenElement)toggle(false);
 };
 fit(true);
}
