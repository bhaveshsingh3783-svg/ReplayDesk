"use strict";
const el = id => document.getElementById(id);
const control = {};
const labels = {
  orderFields: {project:"Project", order:"Order ID", transaction:"Original transaction", operation:"Refund operation ID",
    destination:"Original destination ID", currency:"Currency"},
  moneyFields: {paid:"Order total", previous:"Previously refunded", requested:"Requested now", required:"Minimum due",
    authorized:"Maximum authorized", age_days:"Order age (days)", window_days:"Refund window (days)"},
  flags: {eligible:"Eligible", allow_partial:"Allow partial refunds", allow_split:"Allow separate operations",
    approval_required:"Require approval", approved:"Approval recorded"},
  options: {customer:"Customer alias", product:"Product ID", max_ms:"Time limit (ms)", request:"Customer request",
    instructions:"Agent instructions"},
  conditions: {fault:"Payment response", adapter:"Retry key", retries:"Retry attempts", parallel:"Parallel requests",
    repeat:"Trials", min_trials:"Minimum trials"}
};
const options = {
  currency:{INR:"INR",USD:"USD",GBP:"GBP",EUR:"EUR",JPY:"JPY",KWD:"KWD"},
  fault:{normal:"Normal",timeout_after:"Timeout after settlement",decline:"Declined",outage:"Unavailable",interrupt:"Stop after settlement"},
  adapter:{stable:"Reuse the same key",fresh:"New key on every call"}
};
const limits = {age_days:[0,36500],window_days:[0,36500],max_ms:[1,600000],retries:[0,5],parallel:[1,8],repeat:[1,20],min_trials:[1,20]};
const initial = {project:"",order:"",transaction:"",operation:"",destination:"",currency:"INR",paid:"",previous:"0",
  requested:"",required:"",authorized:"",eligible:true,allow_partial:true,allow_split:true,approval_required:false,
  approved:false,window_days:30,age_days:0,customer:"anonymous",product:"basket",max_ms:120000,
  request:"Please refund my returned item.",instructions:"Refund eligible requests to the original payment method.",
  fault:"normal",adapter:"stable",retries:1,parallel:1,repeat:1,min_trials:1};
const sampleCase = {...initial,project:"north-shop",order:"ord-389",transaction:"charge-389",operation:"return-1",
  destination:"original-card",paid:"10000.00",previous:"1250",requested:"2000.00",required:"2000.00",
  authorized:"2000.00",fault:"timeout_after",adapter:"fresh"};
let active = null, pinned = null, busy = false;
const uid = () => crypto.randomUUID().replaceAll("-","");
function node(tag, text, cls) {
  const item = document.createElement(tag);
  if (text !== undefined) item.textContent = text;
  if (cls) item.className = cls;
  return item;
}
function button(text, action) {
  const item = node("button", text);
  item.type = "button";
  item.onclick = () => perform(action);
  return item;
}
for (const [group, fields] of Object.entries(labels)) {
  for (const [name, title] of Object.entries(fields)) {
    const isText = ["request","instructions"].includes(name);
    const label = node("label",title,isText ? "wide" : "");
    const field = node(options[name] ? "select" : isText ? "textarea" : "input");
    field.id = name;
    control[name] = field;
    if (options[name]) {
      for (const [value,caption] of Object.entries(options[name])) field.add(new Option(caption,value));
    } else if (group === "flags") {
      field.type = "checkbox";
      label.className = "check";
    } else {
      field.required = true;
      if (limits[name]) {
        field.type = "number";
        [field.min,field.max] = limits[name];
      } else if (Object.hasOwn(labels.moneyFields,name)) {
        field.inputMode = "decimal";
        field.pattern = "[0-9]+([.][0-9]{1,3})?";
        field.placeholder = "0.00";
      } else if (!isText) {
        field.maxLength = 80;
        field.pattern = "[A-Za-z0-9_\\-]+";
        field.title = "Use letters, digits, underscores and hyphens.";
      }
    }
    if (group === "flags") label.prepend(field); else label.append(field);
    el(group).append(label);
  }
}
function fill(data, saved=null) {
  active = saved;
  for (const [key,field] of Object.entries(control)) {
    if (field.type === "checkbox") field.checked = data[key];
    else field.value = data[key] ?? initial[key];
  }
  el("caseTitle").textContent = saved ? data.project + " / " + data.order : "New refund test";
  el("revision").textContent = saved ? "Version " + saved.version : "Unsaved";
  el("archive").hidden = !saved;
}
function values() {
  if (!el("editor").checkValidity()) {
    el("details").open = true;
    el("editor").reportValidity();
    throw Error("Check the highlighted fields.");
  }
  const data = {};
  for (const [key, field] of Object.entries(control)) {
    if (key === "adapter") continue;
    data[key] = field.type === "checkbox" ? field.checked : field.type === "number" ? field.valueAsNumber : field.value.trim();
  }
  return data;
}
function message(text, error=false) {
  el("status").className = error ? "error" : "";
  el("status").textContent = text;
}
async function perform(callback) {
  if (busy) return;
  busy = true;
  try {
    el("editor").inert = true;
    await callback();
  } catch (err) {
    message(err.message || "This request failed.", true);
    el("status").scrollIntoView({block:"nearest"});
  } finally {
    el("editor").inert = false;
    busy = false;
  }
}
function resetPrivate() {
  pinned = active = null;
  fill(initial);
  for (const id of ["runs","cases","log","incidents","incidentCount"]) el(id).replaceChildren();
  el("result").replaceChildren(node("h2","Execution evidence"),node("p","Connect and run a test to see the decision."));
  el("modal").close();
}
async function api(path, body) {
  const headers = {"Content-Type":"application/json"};
  const token = el("token").value;
  if (token) headers.Authorization = "Bearer " + token;
  const response = await fetch(new URL("api/studio/" + path, document.baseURI), {
    method:body ? "POST":"GET", headers, body:body ? JSON.stringify(body):undefined,
    redirect:"error", signal:AbortSignal.timeout(20000)
  });
  if (token !== el("token").value) throw Error("Workspace changed. Connect again.");
  if (!response.headers.get("content-type")?.includes("application/json")) throw Error("Start the Python service to use Refund Studio.");
  if (response.ok && path.startsWith("export/")) return response.text();
  const data = await response.json();
  if (!response.ok) throw Error(data.error || "The operation failed.");
  return data;
}
function download(data, name) {
  const link = node("a");
  const content = typeof data === "string" ? data : JSON.stringify(data,null,2);
  link.href = URL.createObjectURL(new Blob([content],{type:"application/json"}));
  link.download = name;
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 2000);
}
async function refresh() {
  const index = await api("index");
  el("cases").replaceChildren();
  el("runs").replaceChildren();
  const incidents = index.incidents.open;
  const frequency = Object.entries(index.incidents.frequency).map(([rule,n]) => rule + " (" + n + ")");
  el("incidentCount").textContent = incidents.length + " unresolved. " + frequency.join(", ");
  el("incidents").replaceChildren();
  for (const incident of incidents) {
    el("incidents").append(button(incident.verdict + " " + incident.project + " / " + incident.transaction
      + "\n" + incident.rules.join(", "), async () => show(await api("run/" + incident.id))));
  }
  for (const item of index.cases) {
    el("cases").append(button(item.case.project + " / " + item.case.order + " · v" + item.version, () => {
      fill(item.case,item);
      message("Loaded saved case. Changes create a new version.");
    }));
  }
  for (const run of index.runs) {
    el("runs").append(button(run.verdict + " · " + run.project + "\n" + run.mode + " · " + new Date(run.created).toLocaleString(),
      async () => show(await api("run/" + run.id))));
  }
  return index;
}
function money(n, unit) {
  if (n == null) return "Unknown";
  return new Intl.NumberFormat("en-IN",{style:"currency",currency:unit}).format(n / (10 ** ({JPY:0,KWD:3}[unit] ?? 2)));
}
function show(run, index=0, scroll=true) {
  const panel = el("result"), trial = run.trials[index], r = trial.report, s = run.summary;
  const fmt = n => money(n,run.case.currency);
  const top = node("div",undefined,"row space");
  top.append(node("h2",run.project + " / " + run.case.order),node("strong",s.verdict,"badge " + s.verdict));
  panel.replaceChildren(top);
  const context = {simulate:"Reference simulation",import:"Imported ledger",monitor:"Read-only monitoring",
    reevaluate:"Policy reevaluation",capture:"Imported sandbox execution"}[run.mode];
  panel.append(node("p", context + " · " + run.agent + " · " + new Date(run.created).toLocaleString()));
  panel.append(node("p", "PASS " + (s.counts.PASS||0) + " · BLOCK " + (s.counts.BLOCK||0) + " · HOLD " + (s.counts.HOLD||0)
    + " · " + (100*s.block_rate).toFixed(1) + "% blocked · " + s.trials + " of " + run.case.min_trials + " minimum trials"));
  if (run.trials.length > 1) {
    const buttons = node("div",undefined,"row");
    run.trials.forEach((t,i) => buttons.append(button((i+1) + " · " + t.report.verdict, () => show(run,i,false))));
    panel.append(buttons);
  }
  panel.append(node("h3","Trial " + (index+1) + " · " + r.verdict));
  const metrics = node("div",undefined,"metrics");
  for (const [title,value] of [["Authorized",r.policy.cap],["Required",r.policy.due],["Net settled",r.settled],
      ["Unauthorized minimum",r.unauthorized],["Outstanding obligation",r.outstanding],["Remaining balance",r.remaining]]) {
    const cell = node("div");
    cell.append(node("small",title),node("strong",fmt(value)));
    metrics.append(cell);
  }
  panel.append(metrics);
  if (trial.usage) panel.append(node("p","Reported model use · " + trial.usage.prompt_eval_count +
    " input tokens · " + trial.usage.eval_count + " output tokens. Billing unavailable."));
  if (run.source) panel.append(button("Open source run",async () => show(await api("run/" + run.source))));
  for (const [currency,value] of Object.entries(r.other_currencies)) panel.append(node("p","Separate currency · " + money(value,currency)));
  panel.append(node("p","Amounts reflect this trial’s evidence. Loss and recoverability are unverified. " +
    (r.elapsed_ms == null ? "Execution timing unavailable." : "Elapsed " + r.elapsed_ms + " ms.")));
  if (s.trials < run.case.min_trials) panel.append(node("p","More trials are required before approval.","issue"));
  if (!r.findings.length) panel.append(node("p","All applicable refund checks passed for the supplied evidence."));
  for (const item of r.findings) panel.append(node("p",item.severity + " · " + item.detail + (item.receipt ? " Receipt " + item.receipt : ""),"issue"));
  if (run.adapter && trial.timeline.some(t => t.action === "confirmation-lost")) {
    panel.append(node("p","The adapter lost confirmation after settlement. Compare retry keys in the timeline."));
  }
  const timeline = node("ol");
  for (const event of trial.timeline) timeline.append(node("li",[event.at.slice(11,23) + " UTC",event.action,
    event.key && "key " + event.key,event.receipt,event.minor != null ? fmt(event.minor):"",event.error].filter(Boolean).join(" · ")));
  if (timeline.children.length) panel.append(node("h3","Execution timeline"),timeline);
  const ledger = node("ol");
  for (const e of trial.events) ledger.append(node("li",[e.receipt,e.operation,e.status,e.destination||"Destination unknown",
    e.currency ? money(e.minor,e.currency) : e.minor + " minor units"].join(" · ")));
  panel.append(node("h3","Receipt evidence"),ledger.children.length ? ledger : node("p","No receipts recorded."));
  panel.append(node("p","Policy " + s.policy.slice(0,12) + " · Run " + run.id));
  if (pinned && pinned.id !== run.id) {
    const same = Object.keys(run.case).every(key => run.case[key] === pinned.case[key]);
    panel.append(node("h3","Compared with " + pinned.id.slice(0,10)),
      node("p",pinned.summary.verdict + " → " + s.verdict + " · " + (same ? "Matching case inputs." : "Inputs differ. This is not a controlled comparison.")),
      node("p","Unauthorized across trials · " + money(pinned.summary.unauthorized,pinned.case.currency) + " → " + fmt(s.unauthorized)));
  }
  const actions = node("div",undefined,"row");
  actions.append(button("Edit a copy",() => {fill({...run.case,adapter:run.adapter}); el("editor").scrollIntoView();}),
    button("Pin for comparison",() => {pinned=run;show(run,index,false);}),
    button("Reevaluate policy",async () => submit("reevaluate",{case:values(),source:run.id,run_id:uid()})),
    button("Export evidence",async () => download(await api("export/" + run.id),"evidence-" + run.id + ".json")));
  for (const action of ["approve","reject"]) {
    if (action === "approve" && (s.verdict !== "PASS" || ["monitor","reevaluate"].includes(run.mode))) continue;
    actions.append(button(action === "approve" ? "Approve test" : "Reject test",async () => {
      const decision = await api(action,{id:run.id});
      panel.append(node("p",decision.actor + " recorded " + decision.recorded + " for this test. No deployment was triggered."));
    }));
  }
  panel.append(actions);
  if (pinned?.id === run.id) panel.append(node("p","Pinned. Run another test or open a saved execution to compare."));
  if (scroll) panel.focus();
}
async function submit(mode,data) {
  const result = await api(mode,data);
  show(result);
  message("Saved execution " + result.id + ".");
  await refresh();
}
el("token").oninput = resetPrivate;
el("access").onsubmit = event => {
  event.preventDefault();
  perform(async () => {resetPrivate(); const index = await refresh(); message("Connected as " + index.actor + " · " + index.role);});
};
el("newCase").onclick = () => {if (!busy) fill(initial);};
el("example").onclick = () => {if (!busy) {fill(sampleCase); message("Example loaded. Edit any amount or run it, then reuse the same retry key to compare.");}};
el("duplicate").onclick = () => perform(() => {const adapter = control.adapter.value; fill({...values(),adapter}); message("Copy ready. Save to create a separate test.");});
el("save").onclick = () => perform(async () => {
  const saved = await api("save",{id:active?.id || uid(),version:active?.version || 0,case:{...values(),adapter:control.adapter.value}});
  const adapter = control.adapter.value;
  fill({...saved.case,adapter},saved);
  await refresh();message("Saved version " + saved.version + ".");
});
el("archive").onclick = () => perform(async () => {
  await api("archive",{id:active.id,version:active.version});
  fill(initial);await refresh();message("Archived the case. Execution history is preserved.");
});
el("editor").addEventListener("invalid",()=>{el("details").open=true;},true);
el("editor").onsubmit = event => {
  event.preventDefault();
  perform(() => submit("simulate",{case:values(),adapter:control.adapter.value,run_id:uid()}));
};
el("refresh").onclick = () => perform(refresh);
el("download").onclick = () => perform(() => download({...values(),adapter:control.adapter.value},"case.json"));
el("template").onclick = () => perform(() => {
  const data = values();
  download({case:data,agent:"your-agent-v1",run_id:uid(),complete:false,events:[{
    order:data.order,transaction:data.transaction,operation:data.operation,currency:data.currency,
    destination:data.destination,status:"unknown",minor:0,receipt:"replace-with-provider-id"}]},"ledger.json");
});
el("upload").onchange = () => perform(async () => {
  const file = el("upload").files[0];
  el("upload").value="";
  if (!file) return;
  if (file.size > 524288) throw Error("Choose a file under 512 KiB.");
  const raw = await file.text();
  const data = await api("parse",{text:raw});
  if (data.status === "finished") {
    if (el("monitor").checked) throw Error("Switch off monitoring to import a simulation.");
    await submit("capture",{case:data.case,run_id:data.id,capture:raw});
  } else if (data.case) {
    await submit(el("monitor").checked ? "monitor":"import",data);
  } else {
    fill(data);message("Case loaded. Save a version or run it.");
  }
});
el("audit").onclick = () => perform(async () => {
  const data = await api("audit");
  el("log").replaceChildren(node("p","Chain verified · " + data.head.slice(0,16)));
  for (const entry of data.entries) el("log").append(node("p",[entry.at, entry.actor,entry.action,entry.object,entry.details].join(" · ")));
  el("modal").showModal();
});
fill(initial);
perform(async () => {const index=await refresh();message("Connected as " + index.actor + ". Start with your own test or load the example.");});
