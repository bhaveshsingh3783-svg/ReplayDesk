const test = require("node:test");
const assert = require("node:assert/strict");
const {readFileSync} = require("node:fs");
const {spawnSync} = require("node:child_process");
const vm = require("node:vm");
const path = require("node:path");

const root = __dirname;
const app = readFileSync(path.join(root, "web/app.js"), "utf8");
const offline = readFileSync(path.join(root, "web/offline.js"), "utf8");

test("service endpoints preserve managed preview prefixes", () => {
  const definition = app.slice(app.indexOf("const endpoint ="), app.indexOf("const money ="));
  for (const base of ["https://example.test/", "https://example.test/p/replay/?view=preview"]) {
    const context = vm.createContext({URL, document: {baseURI: base}});
    vm.runInContext(definition, context);
    for (const resource of ["/api/config", "/runs", "/runs/abc/report", "/api/metrics"]) {
      const actual = vm.runInContext(`endpoint(${JSON.stringify(resource)})`, context);
      assert.equal(actual, new URL(resource.slice(1), base).href);
    }
  }
});

test("service assets resolve relative to both root and preview routes", () => {
  const html = readFileSync(path.join(root, "web/index.html"), "utf8");
  const assets = [...html.matchAll(/<(?:script|link)[^>]+(?:src|href)="([^"]+)"/g)].map(match => match[1]);
  assert.equal(assets.length, 5);
  for (const asset of assets) {
    assert.ok(!asset.startsWith("/"));
    assert.ok(readFileSync(path.join(root, "web", asset)).length > 0);
  }
});

test("browser simulation matches the Python fixture across scenarios and amounts", () => {
  const context = vm.createContext({performance});
  vm.runInContext(offline.slice(0, offline.indexOf("function showOffline")), context);
  const cases = [];
  for (const scenario of ["delayed", "valid", "policy", "declined", "outage"]) {
    for (const version of ["retry", "policy", "fixed"]) {
      for (const amount of [1, 13759, 79900, 10000000]) {
        cases.push({scenario, version, amount});
      }
    }
  }
  const result = spawnSync(process.env.PYTHON || "python", ["-c",
    "import json,sys,engine; print(json.dumps([engine.run_side(engine.validate(s),s['version']) for s in json.load(sys.stdin)]))"],
    {cwd: root, input: JSON.stringify(cases), encoding: "utf8"});
  assert.equal(result.status, 0, result.stderr);
  const server = JSON.parse(result.stdout);
  for (let index = 0; index < cases.length; index++) {
    const spec = cases[index];
    const browser = vm.runInContext(`simulate(${JSON.stringify(spec)},${JSON.stringify(spec.version)})`, context);
    for (const field of ["verdict", "total", "receipts", "outcome", "checks"]) {
      assert.deepEqual(JSON.parse(JSON.stringify(browser[field])), server[index][field], JSON.stringify({spec, field}));
    }
  }
});

test("route failures produce an actionable error", async () => {
  const definition = app.slice(app.indexOf("async function api("), app.indexOf("let view="));
  const context = vm.createContext({
    AbortSignal,
    endpoint: value => value,
    fetch: async () => ({headers: {get: () => "text/html"}, ok: true})
  });
  vm.runInContext(definition, context);
  await assert.rejects(vm.runInContext('api("/api/config")', context), /deployment route/);
});

test("late initialization responses preserve a newer selected report", async () => {
  const definition = app.slice(app.indexOf("async function init()"), app.indexOf("\ninit();"));
  for (const fails of [false, true]) {
    let finishExample;
    const nodes = Object.fromEntries(["status", "source", "report"].map(id => [id, {textContent: "Selected report"}]));
    const context = vm.createContext({
      view: 0, location: {hash: ""}, $: id => nodes[id],
      api: async resource => resource === "/api/config" ? {model_ready: false} : new Promise((resolve, reject) => {
        finishExample = () => fails ? reject(Error("Delayed outage")) : resolve({});
      }),
      render: () => { nodes.report.textContent = "Stale example"; }
    });
    vm.runInContext(definition, context);
    const pending = vm.runInContext("init()", context);
    await new Promise(resolve => setImmediate(resolve));
    context.view = 1;
    finishExample();
    await pending;
    assert.equal(nodes.report.textContent, "Selected report");
    assert.equal(nodes.source.textContent, "Selected report");
  }
});

test("history selection loads once for changed and current hashes", () => {
  const id = "a".repeat(32);
  const buttons = [];
  const nodes = {};
  const loads = [];
  let hash = "";
  let onHashChange;
  const context = vm.createContext({
    $: name => nodes[name] ||= {toggleAttribute() {}, replaceChildren() {}, append(button) { buttons.push(button); }},
    document: {createElement: () => ({})},
    historyItems: () => [{id, title: "Saved review"}],
    location: {get hash() { return hash; }, set hash(value) { hash = "#" + value; }},
    loadId: value => loads.push(value),
    window: {addEventListener: (event, callback) => { onHashChange = callback; }}
  });
  vm.runInContext(app.slice(app.indexOf("function tab("), app.indexOf('$("consoleTab").onclick')), context);
  vm.runInContext(app.slice(app.indexOf('window.addEventListener("hashchange"'), app.indexOf("function connectServiceMetrics")), context);
  vm.runInContext("tab(true)", context);
  buttons[0].onclick();
  assert.equal(loads.length, 0);
  onHashChange();
  assert.deepEqual(loads, [id]);
  buttons[0].onclick();
  assert.deepEqual(loads, [id, id]);
});

test("a stale failed request cannot clear a newer run", async () => {
  let rejectRequest;
  const nodes = Object.fromEntries(["status", "source", "report"].map(id => [id, {
    textContent: "Current report", replaceChildren() { this.textContent = ""; }
  }]));
  const context = vm.createContext({
    $: id => nodes[id], api: () => new Promise((resolve, reject) => { rejectRequest = reject; })
  });
  const start = app.indexOf("let view=");
  vm.runInContext(app.slice(start, app.indexOf('$("mode").onchange', start)), context);
  const pending = vm.runInContext('loadId("older", false)', context);
  vm.runInContext("view++", context);
  rejectRequest(Error("Old request failed"));
  await pending;
  assert.equal(nodes.report.textContent, "Current report");
  assert.equal(nodes.status.textContent, "Current report");
});
