"use strict";
const $ = selector => document.querySelector(selector);
const main = $("#main"), dialog = $("#dialog");
let board, page = "board", search = "", block = "", statusFilter = "", loadNumber = 0;
let warden = "";
try { warden = sessionStorage.getItem("fixonce.warden") || ""; }
catch { /* Storage can be blocked. Keep this session in memory. */ }
function saveSession(){
  try {
    if(warden) sessionStorage.setItem("fixonce.warden",warden);
    else sessionStorage.removeItem("fixonce.warden");
  } catch { /* The in-memory key still works until reload. */ }
}
const esc = value => String(value ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const id = n => "FX-" + String(n).padStart(3, "0");
const date = ts => new Date(ts * 1000).toLocaleString([], {day:"numeric",month:"short",hour:"2-digit",minute:"2-digit"});
const icons = {
  Plumbing:"M12 3c-2 4-7 8-7 12a7 7 0 0 0 14 0c0-4-5-8-7-12z M8 15a4 4 0 0 0 4 4",
  Electrical:"m13 2-9 12h7l-1 8 10-13h-7z", Internet:"M2 8a16 16 0 0 1 20 0 M5 12a11 11 0 0 1 14 0 M8 16a6 6 0 0 1 8 0 M12 20h.01",
  Facilities:"M5 21h15 M7 21V4l10-1v18 M14 12h.1", layers:"m3 8 9-5 9 5-9 5z M3 12l9 5 9-5 M3 16l9 5 9-5",
  time:"M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0 M12 6v6l4 3", check:"m5 12 4 4L19 6",
  link:"M9 15l6-6 M8 16l-1 1a4 4 0 0 1-6-6l5-5a4 4 0 0 1 6 0 M16 8l1-1a4 4 0 0 1 6 6l-5 5a4 4 0 0 1-6 0",
  search:"M16 16l5 5 M18 10a8 8 0 1 1-16 0 8 8 0 1 1 16 0", plus:"M12 5v14 M5 12h14",
  close:"m6 6 12 12 M18 6 6 18", building:"M3 21h18 M5 21V5h10v16 M15 10h4v11 M8 9h3 M8 13h3 M8 17h3"
};
function icon(name){return `<svg class="ico" aria-hidden="true" viewBox="0 0 24 24"><path d="${icons[name]}"/></svg>`;}
const palette = {Plumbing:"blue",Electrical:"amber",Internet:"lilac",Facilities:"peach"};
function tile(name,color){return `<span class="tile ${color}">${icon(name)}</span>`;}
function badge(status){const cls={"Open":"open","In progress":"progress","Resolved":"resolved"}[status] || "review";return `<span class="badge ${cls}">${esc(status)}</span>`;}
function opts(values, selected){return values.map(v=>`<option ${v===selected?"selected":""}>${esc(v)}</option>`).join("");}
function toast(message){$("#toast").textContent=message;clearTimeout(toast.timer);toast.timer=setTimeout(()=>$("#toast").textContent="",4200);}
async function api(path, data){
  const headers = {};
  if(path.startsWith("/api/warden/") && warden) headers["X-Warden-Key"] = warden;
  if(data) headers["Content-Type"]="application/json";
  const response=await fetch(path,{method:data?"POST":"GET",headers,body:data?JSON.stringify(data):undefined,cache:"no-store"});
  let result;
  try{result=await response.json();}catch{throw Error("The server could not answer. Try again in a moment.");}
  if(!response.ok){const e=Error(result.error || "Request failed.");e.status=response.status;throw e;}
  return result;
}
function hero(title, description, action=""){
  return `<div class="hero"><div><div class="crumb">${icon("building")} Residence operations</div><h1>${title}</h1><p>${description}</p></div>${action}</div>`;
}
function locationLabel(item){
  const parts=[item.block];
  if(item.scope==="Whole block") parts.push("Whole block");
  else {
    if(item.wing) parts.push(item.wing+" wing");
    if(item.scope==="Whole wing") parts.push("Whole wing");
    else if(item.floor) parts.push(item.floor==="Ground"?"Ground floor":"Floor "+item.floor);
  }
  return esc(parts.join(" · "));
}
function row(c){
  return `<button class="incident" data-case="${c.id}">${tile(c.category,palette[c.category])}<span class="maincopy"><span class="id">${id(c.id)} · ${esc(c.category)}</span><span class="rowtitle">${esc(c.title)}</span><span class="meta">${locationLabel(c)} · ${c.reports} report${c.reports===1?"":"s"}</span></span>${badge(c.status)}</button>`;
}
function renderRows(){
  const query=search.trim().toLowerCase();
  const rows=board.incidents.filter(c=>(!block||c.block===block)&&(!statusFilter||c.status===statusFilter)&&
    [id(c.id),c.title,c.description,c.category,c.block].some(t=>t.toLowerCase().includes(query)));
  $("#rows").innerHTML=rows.map(row).join("")||'<div class="empty">No incidents match these filters.</div>';
  $("#count").textContent=rows.length;
  document.querySelectorAll("[data-block]").forEach(b=>b.setAttribute("aria-pressed",String(b.dataset.block===block)));
}
function boardPage(){
  const active=board.incidents.filter(c=>c.status!=="Resolved");
  const linked=board.incidents.reduce((sum,c)=>sum+c.reports-1,0);
  const stats=[[active.length,"Active incidents","layers","mint"],[board.pending,"Awaiting review","time","amber"],
    [linked,"Duplicates linked","link","lilac"],[board.incidents.length-active.length,"Resolved incidents","check","blue"]];
  main.innerHTML=hero("Incident board","Follow repairs across your hostel, from the first report to the final fix.",`<button class="btn" data-new>${icon("plus")} Report an issue</button>`)+
    `<div class="stats">${stats.map(([n,label,i,color])=>`<div class="stat"><strong>${n}</strong>${tile(i,color)}<span class="label">${label}</span></div>`).join("")}</div>
    <div class="layout"><section class="panel"><div class="pad"><div class="section-head"><div class="group"><h2>Incident register</h2><span class="counter" id="count"></span></div><button class="linkbtn" data-refresh>Refresh</button></div>
    <div class="filters"><label class="search">${icon("search")}<input id="search" aria-label="Search incidents" placeholder="Search incidents" value="${esc(search)}"></label>
    <select id="block" aria-label="Filter by block"><option value="">All blocks</option>${opts(board.blocks,block)}</select>
    <select id="status" aria-label="Filter by status"><option value="">All statuses</option>${opts(board.statuses,statusFilter)}</select></div></div><div class="rows" id="rows"></div></section>
    <aside class="side"><section class="panel pad"><h2>Block overview</h2><div class="blockgrid">${board.blocks.map(b=>`<button class="block" data-block="${esc(b)}"><b>${esc(b)}</b><span class="meta">${active.filter(c=>c.block===b).length} active</span></button>`).join("")}</div></section>
    <section class="panel pad"><h2>Recent activity</h2>${board.activity.slice(0,4).map(a=>`<div class="activity"><i></i><div><button data-case="${a.incident_id}">${esc(a.note)}</button><div class="meta">${id(a.incident_id)} · ${date(a.created)}</div></div></div>`).join("")||'<p class="empty">Repair updates will appear here.</p>'}</section></aside></div>`;
  renderRows();
  $("#search").oninput=e=>{search=e.target.value;renderRows();};
  $("#block").onchange=e=>{block=e.target.value;renderRows();};
  $("#status").onchange=e=>{statusFilter=e.target.value;renderRows();};
}
function modal(label,title,body){
  $("#dialog-body").innerHTML=`<div class="modalhead"><div><div class="eyebrow">${esc(label)}</div><h2 id="dialog-title">${esc(title)}</h2></div><button class="iconbtn" data-close aria-label="Close dialog">${icon("close")}</button></div><div class="body">${body}</div>`;
  if(!dialog.open) dialog.showModal();
}
function trackList(){
  try {
    const entries=JSON.parse(localStorage.getItem("fixonce.receipts") || "[]");
    if(!Array.isArray(entries))return [];
    return entries.filter(r=>typeof r?.code==="string" && /^[A-F0-9]{12}$/i.test(r.code)
      && typeof r.title==="string").slice(0,30);
  } catch { return []; }
}
function remember(code,title){
  try {
    const receipts=[{code,title},...trackList().filter(r=>r.code!==code)];
    localStorage.setItem("fixonce.receipts",JSON.stringify(receipts.slice(0,30)));
    return true;
  } catch { return false; }
}
function newReport(){
  const key=crypto.randomUUID();
  modal("Student report","Report an issue",`<p class="helper">Describe the fault and its location. Confirmed incident details are visible on the board. Leave out names and phone numbers.</p>
  <form id="report" class="stack"><div class="two"><label class="field">Hostel block<select required name="block"><option value="">Choose block</option>${opts(board.blocks)}</select></label>
  <label class="field">Category<select required name="category"><option value="">Choose category</option>${opts(board.categories)}</select></label></div>
  <div class="two"><label class="field">Wing<select name="wing"><option value="">Unspecified</option>${opts(board.wings)}</select></label><label class="field">Floor<select name="floor"><option value="">Unspecified</option>${opts(board.floors)}</select></label></div><label class="field">Short title<input required minlength="4" maxlength="100" name="title" placeholder="e.g. Dry taps in east washrooms"></label>
  <label class="field">Details<textarea required minlength="5" maxlength="1000" name="description" placeholder="Where did it happen? What did you notice?"></textarea></label>
  <div class="error" role="alert"></div><div class="actions end"><button type="button" class="plain" data-close>Cancel</button><button class="btn">Submit report</button></div></form>`);
  submit("#report",async data=>{
    const r=await api("/api/reports",{...data,request_key:key});
    const saved=remember(r.code,data.title);
    modal("Report received","Your report is in the queue",`<p>The warden will check whether it belongs to an existing repair. ${saved?'Saved on this browser. Keep the code to track from another device.':'This browser could not save your report code. Copy it before closing this window.'}</p><div class="ticket">${esc(r.code)}</div><div class="actions end"><button class="btn" data-track="${esc(r.code)}">Track this report</button></div>`);
    await refresh();
  });
}
function timeline(c){
  return `<h3 class="subhead">Repair timeline</h3><ul class="updates">${c.updates.map(u=>`<li><span class="id">${date(u.created)}</span> ${badge(u.status)}<p class="prose">${esc(u.note)}</p></li>`).join("")}</ul>`;
}
async function openCase(n){
  const c=await api("/api/incidents/"+n);
  const edit=page==="warden" && !!warden;
  modal(id(c.id)+" · "+c.category,c.title,`${badge(c.status)} <span class="meta">${locationLabel(c)} · ${c.reports} linked report${c.reports===1?"":"s"}</span><p class="prose">${esc(c.description)}</p>
  ${edit?`<form class="stack" id="update"><h3 class="subhead">Post a repair update</h3><label class="field">Status<select name="status">${opts(board.statuses,c.status)}</select></label><label class="field">Affected area<select name="scope">${opts(board.scopes.filter(v=>v!=="Whole wing"||c.wing),c.scope)}</select></label><label class="field">Repair note<textarea name="note" required minlength="3" maxlength="400"></textarea></label><div class="error" role="alert"></div><button class="btn">Post update</button></form>`:""}${timeline(c)}`);
  if(edit)submit("#update",async d=>{await api("/api/warden/incidents/"+n+"/updates",{...d,previous:c.status});dialog.close();await refresh();toast("Repair update posted.");});
}
async function showTracking(code){
  const {report:r,incident:c}=await api("/api/track",{code});
  modal("Report tracking · "+code,r.title,`${badge(c?c.status:"Awaiting review")} <span class="meta">${locationLabel(r)} · ${esc(r.category)}</span>
    <p class="prose">${esc(r.description)}</p><p class="meta">Reported ${date(r.created)}</p>
    ${c?`<hr class="muteline"><div class="eyebrow">Linked repair · ${id(c.id)}</div><h3>${esc(c.title)}</h3>${timeline(c)}`:'<p class="helper">Your report is waiting for a warden to review it.</p>'}
    <button class="plain" data-track="${esc(code)}">Refresh status</button>`);
}
function trackPage(){
  main.innerHTML=hero("Track a report","Use your tracking code to see the review decision and the latest repair note.")+
    `<section class="panel pad narrow"><form id="lookup" class="stack"><label class="field">Tracking code<input name="code" required minlength="12" maxlength="12" placeholder="12-character code" autocomplete="off"></label><div class="error" role="alert"></div><div><button class="btn">Find report</button></div></form></section>
    <section class="panel pad narrow spaced"><h2>Saved on this browser</h2><div class="spaced">${trackList().map(r=>`<div class="saved"><button class="linkbtn" data-track="${esc(r.code)}">${esc(r.title)}</button><span class="id">${esc(r.code)}</span></div>`).join("")||'<span class="meta">Reports you submit here will appear in this list.</span>'}</div></section>`;
  submit("#lookup",d=>showTracking(d.code.trim().toUpperCase()));
}
function login(){
  main.innerHTML=hero("Warden desk","Review incoming reports, link duplicates, and publish repair updates.")+
    `<section class="panel pad narrow"><h2>Unlock the desk</h2><p class="helper">Use the project owner’s warden key. For a local demo, the key appears in the startup window.</p><form id="login" class="stack">
    <label class="field">Warden key<input type="password" name="key" required autocomplete="off"></label><div class="error" role="alert"></div><div><button class="btn">Unlock desk</button></div></form></section>`;
  submit("#login",async d=>{warden=d.key.trim();try{const q=await api("/api/warden/queue");saveSession();desk(q.reports);}catch(e){warden="";throw e;}});
}
function desk(reports){
  main.innerHTML=hero("Warden desk","Review incoming reports, link duplicates, and publish repair updates.",'<button class="plain" data-lock>Lock desk</button>')+
    `<div class="layout"><section class="panel"><div class="pad section-head"><div class="group"><h2>Review queue</h2><span class="counter">${reports.length}</span></div><button class="linkbtn" data-refresh>Refresh</button></div>
    ${reports.map(r=>`<article class="reviewcard"><div class="id">REPORT ${r.id} · ${locationLabel(r)} · ${esc(r.category)}</div><h3>${esc(r.title)}</h3><p class="prose">${esc(r.description)}</p><span class="meta">${date(r.created)}</span>
    ${r.matches.map(m=>{const c=board.incidents.find(x=>x.id===m.incident_id);return `<div class="match"><div class="eyebrow">Suggested incident</div><button class="linkbtn" data-case="${m.incident_id}">${id(m.incident_id)} · ${esc(c?.title||"View incident")}</button><p class="meta">${esc(m.reason)} · Same block and category</p><button class="soft" data-review="${r.id}" data-target="${m.incident_id}">Link to ${id(m.incident_id)}</button></div>`;}).join("")||'<p class="helper">No recent incident met the matching rules.</p>'}
    <button class="plain spaced" data-review="${r.id}" data-target="">Open separate incident</button></article>`).join("")||'<div class="reviewcard">All reports reviewed.</div>'}</section>
    <section class="panel"><div class="pad"><h2>Manage repairs</h2><p class="helper">Select an incident to post an update.</p></div><div class="rows">${board.incidents.map(row).join("")||'<p class="empty">Reviewed incidents appear here.</p>'}</div></section></div>`;
}
function submit(selector, fn){
  const form=$(selector);
  form.onsubmit=async e=>{e.preventDefault();const b=form.querySelector("button:not([type=button])");if(b.disabled)return;b.disabled=true;
    const error=form.querySelector(".error");error.textContent="";
    try{await fn(Object.fromEntries(new FormData(form)));}catch(ex){error.textContent=ex.message;}finally{b.disabled=false;}};
}
async function refresh(){
  const ticket=++loadNumber, dest=["track","warden"].includes(location.hash.slice(1))?location.hash.slice(1):"board";
  if(page!==dest && dialog.open)dialog.close();page=dest;
  document.querySelectorAll("[data-nav]").forEach(a=>{if(a.dataset.nav===page)a.setAttribute("aria-current","page");else a.removeAttribute("aria-current");});
  try{
    const b=await api("/api/board"); if(ticket!==loadNumber)return;board=b;
    if(page==="track") trackPage();
    else if(page==="warden"){
      if(!warden)return login();
      try{const q=await api("/api/warden/queue");if(ticket===loadNumber)desk(q.reports);}
      catch(e){if(e.status!==403)throw e;warden="";saveSession();login();}
    }else boardPage();
  }catch(e){if(ticket===loadNumber)main.innerHTML=`<section class="panel pad"><h2>Couldn’t load the workspace</h2><p>${esc(e.message)}</p><button class="btn" data-refresh>Try again</button></section>`;}
}
document.addEventListener("click",async e=>{
  const b=e.target.closest("button");if(!b)return;
  try{
    if(b.hasAttribute("data-close"))dialog.close();
    else if(b.hasAttribute("data-new"))newReport();
    else if(b.dataset.case)await openCase(b.dataset.case);
    else if(b.dataset.track)await showTracking(b.dataset.track);
    else if(b.hasAttribute("data-refresh"))await refresh();
    else if(b.dataset.block){block=block===b.dataset.block?"":b.dataset.block;$("#block").value=block;renderRows();}
    else if(b.hasAttribute("data-lock")){warden="";saveSession();login();}
    else if(b.dataset.review){b.disabled=true;await api("/api/warden/reports/"+b.dataset.review+"/review",{incident_id:b.dataset.target?Number(b.dataset.target):null});await refresh();toast("Review saved.");}
  }catch(ex){b.disabled=false;toast(ex.message);}
});
window.addEventListener("hashchange",refresh);
refresh();
