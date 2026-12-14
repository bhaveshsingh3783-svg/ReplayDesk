/* Real Chromium UI checks against an isolated running Python service. */
const assert = require("node:assert/strict");
const fs = require("node:fs/promises");
const os = require("node:os");
const path = require("node:path");
const net = require("node:net");
const {spawn} = require("node:child_process");

const root = __dirname;
const delay = ms => new Promise(resolve => setTimeout(resolve, ms));

async function eventually(check, label, timeout = 15000) {
  const end = Date.now() + timeout;
  while (Date.now() < end) {
    try {
      const result = await check();
      if (result) return result;
    } catch {}
    await delay(100);
  }
  throw Error("Timed out waiting for " + label);
}

async function freePort() {
  const listener = net.createServer();
  await new Promise(resolve => listener.listen(0, "127.0.0.1", resolve));
  const port = listener.address().port;
  await new Promise(resolve => listener.close(resolve));
  return port;
}

async function protocol(url) {
  const socket = new WebSocket(url);
  await new Promise((resolve, reject) => {
    socket.addEventListener("open", resolve, {once: true});
    socket.addEventListener("error", reject, {once: true});
  });
  let sequence = 0;
  const pending = new Map();
  const errors = [];
  const network = [];
  socket.addEventListener("message", event => {
    const message = JSON.parse(event.data);
    if (["Network.requestWillBeSent", "Network.responseReceived", "Network.loadingFailed"].includes(message.method)) {
      network.push({method: message.method, url: message.params.request?.url || message.params.response?.url,
        status: message.params.response?.status, error: message.params.errorText});
    }
    if (message.method === "Runtime.exceptionThrown") errors.push(message.params.exceptionDetails);
    const operation = pending.get(message.id);
    if (!operation) return;
    pending.delete(message.id);
    clearTimeout(operation.timer);
    if (message.error) operation.reject(Error(message.error.message));
    else operation.resolve(message.result);
  });
  return {
    errors, network,
    close: () => socket.close(),
    send(method, params = {}) {
      return new Promise((resolve, reject) => {
        const id = ++sequence;
        const timer = setTimeout(() => {
          pending.delete(id);
          reject(Error("Browser command timed out - " + method));
        }, 30000);
        pending.set(id, {resolve, reject, timer});
        socket.send(JSON.stringify({id, method, params}));
      });
    }
  };
}

async function main() {
  const temporary = await fs.mkdtemp(path.join(os.tmpdir(), "replaydesk-ui-"));
  const profile = path.join(temporary, "browser");
  const downloads = path.join(temporary, "downloads");
  await fs.mkdir(downloads);
  const port = await freePort();
  const base = "http://127.0.0.1:" + port;
  const browserPath = process.env.CHROME_PATH || "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe";
  await fs.access(browserPath);
  let browser, page, browserControl;
  const service = spawn(process.env.PYTHON || "python", ["app.py"], {
    cwd: root, stdio: "ignore", windowsHide: true,
    env: {...process.env, HOST: "127.0.0.1", PORT: String(port), REPLAY_DB: path.join(temporary, "test.db"),
      REPLAY_WORKSPACE_TOKEN: "isolated-ui-test", REPLAY_USERS: "", OPENAI_API_KEY: "", REPLAY_OPERATOR_TOKEN: ""}
  });
  try {
    await eventually(async () => (await fetch(base + "/health")).ok, "service health");
    browser = spawn(browserPath, ["--headless=new", "--disable-gpu", "--no-proxy-server", "--no-first-run", "--no-default-browser-check",
      "--remote-debugging-port=0", "--user-data-dir=" + profile, "about:blank"],
      {stdio: "ignore", windowsHide: true});
    const active = await eventually(async () => (await fs.readFile(path.join(profile, "DevToolsActivePort"), "utf8")).split("\n"), "browser startup");
    const debugBase = "http://127.0.0.1:" + active[0];
    browserControl = await protocol("ws://127.0.0.1:" + active[0] + active[1]);
    const targets = await (await fetch(debugBase + "/json/list")).json();
    page = await protocol(targets.find(target => target.type === "page").webSocketDebuggerUrl);
    await page.send("Runtime.enable");
    await page.send("Runtime.evaluate", {expression: "document.readyState", returnByValue: true});
    await page.send("Page.enable");
    await page.send("Network.enable");
    await browserControl.send("Browser.setDownloadBehavior", {behavior: "allow", downloadPath: downloads});
    async function evaluate(expression) {
      const response = await page.send("Runtime.evaluate", {expression, awaitPromise: true, returnByValue: true});
      if (response.exceptionDetails) throw Error(JSON.stringify(response.exceptionDetails));
      return response.result.value;
    }
    const idle = () => eventually(() => evaluate("typeof busy !== 'undefined' && !busy"), "UI operation");
    async function click(id) {
      await evaluate(`document.getElementById(${JSON.stringify(id)}).click()`);
      await idle();
    }
    await page.send("Emulation.setDeviceMetricsOverride", {width: 1440, height: 1100, deviceScaleFactor: 1, mobile: false});
    await page.send("Page.navigate", {url: base + "/workspace"});
    await idle();
    assert.match(await evaluate("document.getElementById('status').textContent"), /workspace token/i);
    await evaluate("document.getElementById('token').value='wrong'");
    await click("connect");
    assert.match(await evaluate("document.getElementById('status').textContent"), /workspace token/i);
    await evaluate("document.getElementById('token').value='isolated-ui-test'");
    await click("connect");
    assert.match(await evaluate("document.getElementById('status').textContent"), /connected/);
    await click("sample");
    assert.equal(await evaluate("document.getElementById('verdict').textContent"), "BLOCK");
    assert.equal(await evaluate("document.querySelectorAll('#report tbody tr').length"), 2);
    assert.ok(await evaluate("document.getElementById('report').textContent.includes(new Intl.NumberFormat(undefined, {style:'currency', currency:'INR'}).format(1598))"));
    await click("replay");
    assert.match(await evaluate("document.getElementById('comparison').textContent"), /PASS/);
    await click("export");
    const exportPath = path.join(downloads, "ReplayDesk-review.json");
    const exported = await eventually(async () => JSON.parse(await fs.readFile(exportPath, "utf8")), "evidence download");
    assert.equal(exported.report.verdict, "BLOCK");
    assert.equal(exported.sandbox.result.verdict, "PASS");
    const screenshots = [];
    for (const width of [1440, 768, 375]) {
      await page.send("Emulation.setDeviceMetricsOverride", {width, height: 1100, deviceScaleFactor: 1, mobile: width < 500});
      await delay(200);
      assert.ok(await evaluate("document.documentElement.scrollWidth <= innerWidth"), "horizontal page overflow at " + width);
      const shot = await page.send("Page.captureScreenshot", {format: "png", captureBeyondViewport: false});
      const name = "WORKSPACE-" + width + ".png";
      await fs.writeFile(path.join(root, "evidence", name), Buffer.from(shot.data, "base64"));
      screenshots.push(name);
    }
    await page.send("DOM.enable");
    const {root: documentRoot} = await page.send("DOM.getDocument");
    const {nodeId} = await page.send("DOM.querySelector", {nodeId: documentRoot.nodeId, selector: "#file"});
    await page.send("DOM.setFileInputFiles", {nodeId, files: [path.join(root, "examples/refund-run.json")]});
    await idle();
    assert.match(await evaluate("document.getElementById('resultTitle').textContent"), /integration-store/);
    const longIdentifiers = JSON.parse(await fs.readFile(path.join(root, "examples/refund-run.json"), "utf8"));
    longIdentifiers.project = "p".repeat(80);
    longIdentifiers.run_id = "r".repeat(80);
    const longFile = path.join(temporary, "long-identifiers.json");
    await fs.writeFile(longFile, JSON.stringify(longIdentifiers));
    await page.send("DOM.setFileInputFiles", {nodeId, files: [longFile]});
    await idle();
    assert.ok(await evaluate("document.getElementById('resultTitle').textContent.includes('p'.repeat(80))"));
    assert.ok(await evaluate("document.documentElement.scrollWidth <= innerWidth"), "long identifiers overflow at 375 pixels");
    const invalid = path.join(temporary, "invalid.json");
    await fs.writeFile(invalid, "not json");
    await page.send("DOM.setFileInputFiles", {nodeId, files: [invalid]});
    await idle();
    assert.match(await evaluate("document.getElementById('status').textContent"), /not valid JSON/);
    await evaluate("document.querySelector('#history button').click()");
    await idle();
    assert.equal(await evaluate("document.getElementById('verdict').textContent"), "BLOCK");
    await page.send("Page.reload");
    await eventually(() => evaluate("document.getElementById('token')?.value === '' && typeof busy !== 'undefined' && !busy"), "reload");
    assert.match(await evaluate("document.getElementById('status').textContent"), /workspace token/i);
    assert.equal(await evaluate("document.querySelectorAll('#history button').length"), 0);
    assert.equal(await evaluate("document.getElementById('resultTitle').textContent"), "Execution review");
    assert.equal(await evaluate("document.getElementById('verdict').textContent"), "Ready to import");
    assert.equal(await evaluate("document.querySelectorAll('#report tbody tr').length"), 0);
    assert.equal(await evaluate("document.getElementById('comparison').textContent"), "");
    assert.equal(await evaluate("document.getElementById('actions').hidden"), true);
    await evaluate("document.getElementById('token').value='isolated-ui-test'");
    await click("connect");
    assert.equal(await evaluate("document.querySelectorAll('#history button').length"), 3);
    await page.send("Page.navigate", {url: base + "/studio"});
    await eventually(() => evaluate("!!document.getElementById('newCase') && typeof busy !== 'undefined' && !busy"), "studio");
    await evaluate("document.querySelector('#token').value='isolated-ui-test';document.querySelector('#access').requestSubmit()");
    await idle();
    await click("example");
    await evaluate("document.querySelector('#required').value='143.27';document.querySelector('#requested').value='143.27';document.querySelector('#authorized').value='143.27'");
    await click("save");
    assert.equal(await evaluate("document.querySelector('#revision').textContent"), "Version 1");
    await click("execute");
    assert.equal(await evaluate("document.querySelector('#result .badge')?.textContent"), "BLOCK");
    assert.match(await evaluate("document.querySelector('#result').textContent"), /143\.27/);
    await evaluate("[...document.querySelectorAll('#result button')].find(x=>x.textContent==='Pin for comparison').click()");
    await idle();
    await evaluate("document.querySelector('#adapter').value='stable'");
    await click("execute");
    assert.equal(await evaluate("document.querySelector('#result .badge').textContent"), "PASS");
    assert.match(await evaluate("document.querySelector('#result').textContent"), /Matching case inputs/);
    for (const width of [1440, 768, 375]) {
      await page.send("Emulation.setDeviceMetricsOverride", {width, height: 1100, deviceScaleFactor: 1, mobile: width < 500});
      await evaluate("window.scrollTo(0,0)");
      await delay(150);
      assert.ok(await evaluate("document.documentElement.scrollWidth <= innerWidth"), "studio overflow at " + width);
      const shot = await page.send("Page.captureScreenshot", {format: "png", captureBeyondViewport: true});
      const name = "WORKSPACE-STUDIO-" + width + ".png";
      await fs.writeFile(path.join(root, "evidence", name), Buffer.from(shot.data, "base64"));
      screenshots.push(name);
    }
    await click("audit");
    assert.match(await evaluate("document.querySelector('#log').textContent"), /Chain verified/);
    await evaluate("document.querySelector('#modal').close()");
    await click("archive");
    assert.equal(await evaluate("document.querySelectorAll('#cases button').length"), 0);
    assert.equal(await evaluate("document.querySelectorAll('#runs button').length"), 2);
    const documentId = (await page.send("DOM.getDocument")).root.nodeId;
    const picker = await page.send("DOM.querySelector", {nodeId: documentId, selector: "#upload"});
    async function upload(record) {
      const file = path.join(temporary, "input.json");
      await fs.writeFile(file, typeof record === "string" ? record : JSON.stringify(record));
      await page.send("DOM.setFileInputFiles", {nodeId:picker.nodeId,files:[file]});
      await idle();
    }
    // Keep the original numeric representation for checksummed Python captures.
    const raw = await fs.readFile(path.join(root, "evidence/model-regression.json"),"utf8");
    const recordings = raw.trim().slice(1,-1).split(/,(?=\r?\n  \{\r?\n)/);
    assert.equal(recordings.length,4);
    await upload(recordings[1]);
    assert.match(await evaluate("document.querySelector('#status').textContent"), /Saved execution/);
    assert.match(await evaluate("document.querySelector('#result').textContent"), /qwen3.*input tokens/);
    assert.equal(await evaluate("document.querySelector('#result .badge').textContent"), "BLOCK");
    await upload(recordings[2]);
    assert.equal(await evaluate("document.querySelector('#result .badge').textContent"), "PASS");
    const imported = JSON.parse(await fs.readFile(path.join(root,"examples/partial.json"),"utf8"));
    await upload({...imported,adapter:"fresh"});
    assert.equal(await evaluate("document.querySelector('#adapter').value"),"fresh");
    await click("download");
    const downloaded = await eventually(async () => JSON.parse(await fs.readFile(path.join(downloads,"case.json"),"utf8")), "case download");
    assert.deepEqual(downloaded,{...imported,adapter:"fresh"});
    await click("monitor");
    const events = JSON.parse(recordings[1]).trials[0].events;
    const sample = {agent:"test",case:imported,complete:true,run_id:"first",events:[events[0]]};
    await upload(sample);
    await upload({...sample,run_id:"second",events:[events[1]]});
    assert.match(await evaluate("document.querySelector('#incidentCount').textContent"), /1 unresolved.*duplicate/);
    await upload({...sample,run_id:"third",events:[{...events[1],status:"reversed"}]});
    assert.equal(await evaluate("document.querySelectorAll('#incidents button').length"),0);
    await evaluate("document.querySelector('#token').value='';document.querySelector('#token').dispatchEvent(new Event('input'))");
    assert.equal(await evaluate("document.querySelectorAll('#runs button').length"),0);
    assert.equal(await evaluate("document.querySelector('#result .badge')"),null);
    assert.deepEqual(page.errors, []);
    const receipt = {
      recorded_at: new Date().toISOString(), browser: (await browserControl.send("Browser.getVersion")).product,
      scope: "Real browser, actual local API and temporary SQLite database. Synthetic refund exports.",
      checks: ["missing token", "invalid token", "valid connection", "sample review", "readable currency", "receipt timeline",
        "sandbox comparison", "download original and sandbox", "real file import", "invalid file error", "saved history",
        "reload clears token and displayed private data", "reconnect restores reviews", "no uncaught JavaScript errors",
        "no page overflow at 375, 768 and 1440 pixels", "80-character IDs wrap at 375 pixels",
        "custom 143.27 scenario", "save and archive", "retry BLOCK to stable PASS", "pin comparison", "audit verification",
        "two Qwen imports", "case round trip", "monitor duplicate and reversal", "private panel cleared"], screenshots
    };
    await fs.writeFile(path.join(root, "evidence/PRODUCT-BROWSER.json"), JSON.stringify(receipt, null, 2) + "\n");
    console.log(JSON.stringify(receipt, null, 2));
  } catch (error) {
    console.error(JSON.stringify({browser_network: page?.network, service_exit: service.exitCode}));
    throw error;
  } finally {
    page?.close();
    if (browserControl) {
      await browserControl.send("Browser.close").catch(() => {});
      browserControl.close();
    }
    service.kill();
    browser?.kill();
    // Chromium may retain a profile handle briefly. Only remove our own temp directory.
    const resolved = path.resolve(temporary);
    if (path.dirname(resolved) === path.resolve(os.tmpdir()) && path.basename(resolved).startsWith("replaydesk-ui-")) {
      await fs.rm(resolved, {recursive: true, force: true, maxRetries: 10, retryDelay: 200}).catch(() => {});
    }
  }
}
main().catch(error => {console.error(error); process.exitCode = 1;});
