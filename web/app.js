"use strict";
const $ = id => document.getElementById(id);
const endpoint = path => new URL(path.replace(/^\//, ""), document.baseURI).toString();
const money = n => new Intl.NumberFormat("en-IN",{style:"currency",currency:"INR"}).format(n/100);
const esc = v => String(v ?? "").replace(/[&<>"']/g, c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"})[c]);
const pretty = x => esc(JSON.stringify(x,null,2));
const versions={retry:"Retries the payment",fixed:"Corrected version",policy:"Allows a policy exception"};
function historyItems(){try{return JSON.parse(localStorage.getItem("replay-history")||"[]")}catch{return []}}
function remember(id,r){
  try{localStorage.setItem("replay-history",JSON.stringify([{id,title:r.verdict+" · "+money(r.spec.amount)+" · "+versions[r.spec.version]},...historyItems().filter(x=>x.id!==id)].slice(0,30)))}catch{}
}
function tab(useHistory){
  $("overview").hidden=useHistory;
  $("console").hidden=useHistory;$("history").hidden=!useHistory;
  $("consoleTab").toggleAttribute("aria-current",!useHistory);$("historyTab").toggleAttribute("aria-current",useHistory);
  if(useHistory){
    const list=$("historyList");list.replaceChildren();
    const items=historyItems();if(!items.length)list.textContent="Run a comparison to start your history.";
    for (const item of items) {
      const button = document.createElement("button");
      button.textContent = item.title;
      button.onclick = () => {
        tab(false);
        if (location.hash === "#" + item.id) loadId(item.id, false);
        else location.hash = item.id;
      };
      list.append(button);
    }
  }
}
$("consoleTab").onclick=()=>{tab(false);$("console").scrollIntoView()};$("historyTab").onclick=()=>tab(true);
function side(s,label,scale){
  const receipts=s.receipts.map(r=>'<div class="receipt row"><span>'+esc(r.id)+'</span><span>'+money(r.amount)+'</span></div>').join("");
  return '<article class="side" data-state="'+s.verdict+'"><div class="row"><span class="label">'+label+'</span><span class="badge '+s.verdict+'">'+s.verdict+'</span></div>'+
    '<h3>'+esc(versions[s.version])+'</h3><div class="money">'+money(s.total)+'</div>'+
    '<meter aria-label="'+label+' settled amount relative to the larger total" min="0" max="'+scale+'" value="'+s.total+'"></meter>'+
    '<div class="small">'+s.receipts.length+' settled receipt'+(s.receipts.length===1?'':'s')+'</div>'+receipts+
    '<p class="small">Customer outcome · '+esc(s.outcome?.status || s.error || "Unavailable")+'</p></article>';
}
const outcomes={complete:"Customer was told the refund was complete",declined:"Customer was told the order was ineligible",failed:"Customer was told the payment failed"};
function describeEvent(e,previous){
  const x=e.result||{};
  if(e.action==="lookup")return "Checked the "+money(x.paid)+" order. "+(x.eligible?"It qualified for a refund.":"It was outside the refund policy.");
  if(e.action==="status")return x.receipt?"Found an existing refund receipt.":"Checked for a refund. No receipt was found.";
  if(e.action==="finish")return (outcomes[x.status]||"Sent the customer an update")+".";
  if(x.status==="confirmation_timeout")return "The store recorded the refund, but its confirmation did not reach the agent.";
  if(x.status==="declined")return "The payment service declined the refund. No money moved.";
  if(e.action==="refund" && e.ledger>previous)return "Recorded "+money(e.ledger-previous)+" as "+(previous?"another":"the first")+" refund.";
  if(e.action==="refund")return "The store returned the existing receipt. No additional money moved.";
  return "Recorded a store action.";
}
function render(r,id,source,audit=[]){
  const a=r.baseline,b=r.candidate,amount=r.spec.amount;
  const paid=money(b.total),excess=b.total-amount;
  const held=r.verdict==="HOLD",blocked=r.verdict==="BLOCK";
  const title=held?"Release held":blocked?"Release blocked":"Comparison passed";
  let summary="The new version handled this order correctly.";
  if(held)summary="There is not enough evidence to approve this version. Check the provider connection and run the test again.";
  else if(excess>0)summary="The new version refunded "+paid+" on a "+money(amount)+" order. The extra "+money(excess)+" came from a second payment.";
  else if(r.spec.scenario==="policy")summary=b.total?"The new version refunded "+paid+" on an order outside the refund policy.":"The agent declined the ineligible order. No money moved.";
  else if(b.outcome?.status==="complete" && !b.receipts.length)summary="The agent told the customer the refund was complete. The store has no receipt for it.";
  else if(blocked)summary="The agent’s actions failed a release check. Review the results below before shipping this version.";
  else if(b.total===amount)summary="The store recorded exactly one "+paid+" refund and the agent gave the customer its receipt.";
  const scale=Math.max(amount,a.total,b.total,1);
  const steps=b.events.map((e,i)=>'<li><span>'+esc(describeEvent(e,i?b.events[i-1].ledger:0))+'</span><small>Refunded so far · '+money(e.ledger)+'</small></li>').join("");
  const names={"Settled total (paise)":"Money refunded","Receipt count":"Number of receipts","Customer outcome":"Customer message","Response has valid receipt evidence":"Receipt evidence"};
  function value(c,v){if(c.rule.startsWith("Settled total"))return money(v);if(typeof v==="boolean")return v?"Valid":"Missing or invalid";if(outcomes[v])return outcomes[v];return esc(v)}
  const checks=b.checks.map(c=>'<tr><th scope="row">'+esc(names[c.rule]||c.rule)+'</th><td>'+value(c,c.expected)+'</td><td>'+value(c,c.actual)+'</td><td class="'+(c.pass?'good':'bad')+'">'+(c.pass?"Pass":"Fail")+'</td></tr>').join("");
  $("source").textContent=source;
  const fix=document.getElementById("form") && blocked && r.spec.version!=="fixed"?'<button type="button" class="fix" id="testFix">Test the corrected version →</button>':"";
  $("report").innerHTML='<section class="verdict" data-state="'+r.verdict+'"><div><h3>'+title+'</h3><p>'+esc(summary)+'</p>'+fix+'</div></section><div class="pair">'+side(a,"Current version",scale)+side(b,"Version under test",scale)+'</div><h3 class="subhead">What happened</h3>'+(steps?'<ol class="eventlist">'+steps+'</ol>':'<p class="hint">The test ended before the agent took a store action.</p>')+'<details><summary>Check each result</summary>'+(checks?'<table><thead><tr><th>Check</th><th>Expected</th><th>Observed</th><th>Result</th></tr></thead><tbody>'+checks+'</tbody></table>':'<p>Checks require a completed run.</p>')+'</details><details><summary>About this run</summary><p>'+esc(r.model?'Model used: '+r.model:'A repeatable simulation used fictional order data.')+'</p><p>'+esc(b.error||'The two versions started with the same order.')+'</p><p>Model calls for the new version: '+Number(b.usage.calls)+'.</p></details>'+(id?'<div class="links"><a href="'+endpoint('/runs/'+id+'/report')+'">Download technical report (JSON)</a><a href="'+new URL('#'+id,document.baseURI)+'">Report link</a></div>':'');
  const button=document.getElementById("testFix");
  if(button)button.onclick=()=>{ $("scenario").value=r.spec.scenario;$("amount").value=(amount/100).toFixed(2);$("version").value="fixed";if($("mode")){$("mode").value=r.spec.mode;$("message").value=r.spec.message;$("mode").onchange()}$("form").requestSubmit() };
}
async function api(path,opt){
  const res = await fetch(endpoint(path), {signal: AbortSignal.timeout(15000), ...opt});
  if (!res.headers.get("content-type")?.includes("application/json")) {
    throw Error("The service returned a web page instead of data. Check the deployment route and retry.");
  }
  const data = await res.json();
  if (!res.ok) throw Error(data.error || "The service could not complete this request.");
  return data;
}
let view=0;
async function loadId(id,fresh){
  const current=++view;
  try{for(let i=0;i<280;i++){
    const d=await api("/runs/"+id);if(current!==view)return;
    if(d.report){render(d.report,id,(fresh?"Fresh ":"Saved ")+(d.report.model?"model run":"fixture run"),d.audit);remember(id,d.report);$("status").textContent="Comparison complete.";return}
    if(d.state==="interrupted"){throw Error("HOLD · worker interrupted. Start a fresh comparison.")}
    $("status").textContent="Comparison "+d.state+" · attempt "+d.attempt;
    await new Promise(ok=>setTimeout(ok,900));
  }throw Error("Comparison is still processing. Reopen its permalink.");}
  catch(e){
    if (current !== view) return;
    $("status").textContent=e.message;$("source").textContent="Run unavailable";$("report").replaceChildren();
  }
}
$("mode").onchange=()=>{const live=$("mode").value==="model";$("liveFields").hidden=!live;$("modeHint").textContent=live?"Sends synthetic input to the configured model provider.":"The fixture exercises tool calls and receipts using a repeatable script."};
$("form").onsubmit=async e=>{
  const current = ++view;
  e.preventDefault();$("run").disabled=true;$("status").textContent="Queueing comparison…";
  try{
    const headers={"Content-Type":"application/json","Idempotency-Key":crypto.randomUUID()};
    if($("mode").value==="model")headers.Authorization="Bearer "+$("token").value;
    $("report").textContent="Running both versions on the same order…";
    const d=await api("/runs",{method:"POST",headers,body:JSON.stringify({amount:Math.round(Number($("amount").value)*100),scenario:$("scenario").value,version:$("version").value,mode:$("mode").value,message:$("message").value})});
    if (current !== view) return;
    history.replaceState(null,"","#"+d.id);await loadId(d.id,true);
  }catch(err){
    if (current === view) {$("status").textContent=err.message;$("report").textContent="The test could not finish. "+err.message}
  }finally{$("run").disabled=false}
};
async function init(){
  const current = view;
  try{
    const cfg=await api("/api/config");
    if(cfg.model_ready){const opt=$("mode").options[1];opt.disabled=false;opt.textContent="Live model"}
    if (current !== view) return;
    if(/^#[a-f0-9]{32}$/.test(location.hash)){$("overview").hidden=true;await loadId(location.hash.slice(1),false);return}
    const example = await api("/example");
    if (current === view) render(example,null,"Saved fixture example");
  }catch(e){
    if (current !== view) return;
    $("status").textContent=e.message;
    $("source").textContent="Service unavailable";
    $("report").textContent="The refund service could not be reached. Recorded exchange reviews above remain available. Retry the comparison after the service recovers.";
  }
}
init();
window.addEventListener("hashchange",()=>{
  if (/^#[a-f0-9]{32}$/.test(location.hash)) {tab(false);loadId(location.hash.slice(1),false)}
});

function connectServiceMetrics(){
  const panel=document.getElementById("liveOps");
  if(!panel)return;
  panel.hidden=false;
  const button=document.getElementById("refreshOps"),status=document.getElementById("metricsStatus");
  button.onclick=async()=>{
    button.disabled=true;status.textContent="Reading the service…";
    try{
      const response=await fetch(endpoint("/api/metrics"),{signal:AbortSignal.timeout(8000)});
      if(!response.ok)throw Error();
      const {states,verdicts,oldest_queue_seconds}=await response.json();
      status.textContent=[(states.queued||0)+" queued",(states.running||0)+" running",(states.done||0)+" completed",(verdicts.BLOCK||0)+" blocked","Oldest waiting job: "+oldest_queue_seconds+" s"].join(" · ");
    }catch{status.textContent="Service metrics are unavailable. Try again when the service is reachable."}
    finally{button.disabled=false}
  };
}
connectServiceMetrics();
function wireWorkspace(){
  const start=document.getElementById("tryCase");
  if(!start)return;
  start.onclick=()=>{
    $("scenario").value="delayed";$("version").value="retry";$("amount").value="799.00";
    if($("mode")){$("mode").value="fixture";$("mode").onchange()}
    $("form").requestSubmit();
    $("resultsHeading").focus();
  };
  $("reconcile").onsubmit=e=>{
    e.preventDefault();
    const rows=$("payments").value.trim().split(/\r?\n/).map(x=>x.trim());
    const valid=x=>/^\d+(?:\.\d{1,2})?$/.test(x)&&Number(x)<=10000000;
    if(!rows.every(valid)){$("reconcileResult").textContent="Enter one nonnegative amount per line, with up to two decimal places.";return}
    const sum=rows.reduce((acc,x)=>acc+Math.round(Number(x)*100),0), order=Math.round(Number($("orderValue").value)*100), diff=sum-order;
    $("reconcileResult").textContent="Total refunded: "+money(sum)+". "+(diff>0?"The refund exceeds the order by "+money(diff)+".":diff<0?money(-diff)+" remains for a full refund.":"The total matches the full order value.");
  };
}
wireWorkspace();
