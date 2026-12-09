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
