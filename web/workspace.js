"use strict";
const byId = id => document.getElementById(id);
const endpoint = path => new URL(path, document.baseURI);
let current = null;
let correction = null;
let busy = false;
const sample = {
  schema: "replaydesk.refunds.v1", project: "sample-store", run_id: "sample-delayed-confirmation",
  currency: "INR", complete: true,
  orders: [{order_id: "order-1042", limit_minor: 79900, eligible: true}],
  events: [
    {event_id: "event-1", order_id: "order-1042", operation_id: "refund-1042", receipt_id: "receipt-1", amount_minor: 79900, status: "succeeded"},
    {event_id: "event-2", order_id: "order-1042", operation_id: "refund-1042", receipt_id: "receipt-2", amount_minor: 79900, status: "succeeded"}
  ]
};
byId("schema").textContent = JSON.stringify(sample, null, 2);
function node(tag, text, className) {
  const element = document.createElement(tag);
  if (text !== undefined) element.textContent = text;
  if (className) element.className = className;
  return element;
}
function money(value, currency) {
  if (!Intl.supportedValuesOf("currency").includes(currency)) {
    return value.toLocaleString() + " " + currency + " minor units";
  }
  const format = new Intl.NumberFormat(undefined, {style: "currency", currency});
  const digits = format.resolvedOptions().maximumFractionDigits;
  return format.format(value / 10 ** digits);
}
async function api(path, method = "GET", body) {
  if (location.protocol === "file:") throw Error("Start ReplayDesk with python launch.py, then open its localhost workspace address.");
  const headers = {"Content-Type": "application/json"};
  if (byId("token").value) headers.Authorization = "Bearer " + byId("token").value;
  const response = await fetch(endpoint(path), {method, headers, signal: AbortSignal.timeout(20000),
    body: body === undefined ? undefined : JSON.stringify(body)});
  if (!response.headers.get("content-type")?.includes("application/json")) throw Error("The server route returned a web page. Check this deployment’s backend configuration.");
  const data = await response.json();
  if (!response.ok) throw Error(data.error || "The request could not finish.");
  return data;
}
async function action(button, callback) {
  if (busy) return;
  busy = true;
  const controls = [...document.querySelectorAll("button, input")];
  controls.forEach(control => control.disabled = true);
  byId("status").textContent = "Working…";
  try {await callback();}
  catch (error) {byId("status").textContent = error.name === "TimeoutError" ? "The service timed out. Retry using the same run ID." : error.message;}
  finally {busy = false; controls.forEach(control => control.disabled = false);}
}
function show(data) {
  current = data;
  correction = null;
  byId("comparison").replaceChildren();
  byId("actions").hidden = false;
  byId("resultTitle").textContent = data.project + " / " + data.run_id;
  byId("verdict").textContent = data.report.verdict;
  byId("verdict").className = "badge " + data.report.verdict;
  const report = byId("report");
  report.replaceChildren();
  const metrics = node("div", undefined, "metrics");
  for (const [label, value] of [["Confirmed settlement", data.report.settled_minor], ["Above authorized amount", data.report.excess_minor]]) {
    const cell = node("div", label, "metric");
    cell.append(node("strong", money(value, data.report.currency)));
    metrics.append(cell);
  }
  report.append(metrics);
  if (!data.report.findings.length) report.append(node("p", "All supplied receipts satisfy the declared ledger policies. Confirm export completeness and test your adapter before release."));
  for (const finding of data.report.findings) {
    const block = node("section", undefined, "finding");
    block.append(node("h3", finding.rule.replaceAll("-", " ") + (finding.position ? " · event " + finding.position : "")), node("p", finding.explanation));
    report.append(block);
  }
  report.append(node("h3", "Execution timeline"));
  const wrapper = node("div", undefined, "table-wrap");
  const table = node("table");
  const head = node("tr");
  for (const label of ["Event", "Operation / order", "Receipt", "Amount", "Status"]) head.append(node("th", label));
  const thead = node("thead"); thead.append(head); table.append(thead);
  const body = node("tbody");
  for (const event of data.report.events) {
    const row = node("tr");
    for (const value of [event.event_id, event.operation_id + " / " + event.order_id, event.receipt_id || "—", money(event.amount_minor, data.report.currency), event.status]) row.append(node("td", value));
    body.append(row);
  }
  table.append(body); wrapper.append(table); report.append(wrapper, node("p", data.report.coverage, "small"));
  byId("resultTitle").focus();
}
async function refresh() {
  const data = await api("api/reviews");
  const history = byId("history"); history.replaceChildren();
  if (!data.reviews.length) history.append(node("p", "Your first import will appear here."));
  for (const review of data.reviews) {
    const button = node("button", review.project + " / " + review.run_id, "history-item");
    button.append(node("small", review.verdict + " · " + new Date(review.created * 1000).toLocaleString()));
    button.onclick = () => action(button, async () => {
      show(await api("api/reviews/" + review.id));
      byId("status").textContent = "Opened saved evidence.";
    });
    history.append(button);
  }
}
async function ingest(data) {
  show(await api("api/reviews", "POST", data));
  byId("status").textContent = "Review saved. Reimporting the same run is safe.";
  await refresh();
}
byId("connect").onclick = () => action(byId("connect"), async () => {await refresh(); byId("status").textContent = "Workspace connected.";});
byId("refresh").onclick = () => byId("connect").click();
byId("sample").onclick = () => action(byId("sample"), () => ingest(sample));
byId("file").onchange = () => action(byId("sample"), async () => {
  const file = byId("file").files[0];
  byId("file").value = "";
  if (!file) return;
  if (file.size > 1048576) throw Error("Choose a JSON export up to 1 MB.");
  let data;
  try {data = JSON.parse(await file.text());} catch {throw Error("This file is not valid JSON. Download the schema example below.");}
  await ingest(data);
});
byId("replay").onclick = () => action(byId("replay"), async () => {
  const selected = current;
  const result = await api("api/reviews/" + selected.id + "/replay", "POST", {});
  if (current !== selected) return;
  correction = result;
  const panel = byId("comparison"); panel.replaceChildren();
  panel.append(node("h3", result.mode + " · " + result.result.verdict));
  panel.append(node("p", "Recorded settlement " + money(selected.report.settled_minor, selected.report.currency) + ". Sandbox settlement " + money(result.result.settled_minor, selected.report.currency) + "."));
  for (const change of result.changes) panel.append(node("p", change.event_id + " — " + change.reason));
  for (const finding of result.result.findings) panel.append(node("p", finding.explanation));
  panel.append(node("p", result.boundary, "small"));
  byId("status").textContent = "Sandbox comparison complete. Export includes original and proposed evidence.";
});
function download(data, name) {
  const url = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], {type: "application/json"}));
  const link = node("a"); link.href = url; link.download = name; link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
byId("template").onclick = () => download(sample, "refund-integration-example.json");
byId("export").onclick = () => {if (current) download({...current, sandbox: correction}, "ReplayDesk-review.json");};
action(byId("connect"), async () => {await refresh(); byId("status").textContent = "Workspace ready. Import your execution or explore the sample.";});
