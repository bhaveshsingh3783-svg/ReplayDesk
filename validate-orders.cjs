// Independently score the older exchange/return rules on the same pinned source files.
const fs = require("node:fs");
const path = require("node:path");
const crypto = require("node:crypto");
const audit = require("./web/order-audit.js");
const source = require("./evidence/external-retail.json");
const counts = {PASS:[0,0], HOLD:[0,0], BLOCK:[0,0], SKIP:[0,0]};
const disagreements = [];
for (const [name, expected] of Object.entries(source.source_blobs)) {
  if (!name.includes("/results/")) continue;
  const buffer = fs.readFileSync(path.resolve(process.argv[2],name));
  const hash = crypto.createHash("sha1").update("blob " + buffer.length + "\0").update(buffer).digest("hex");
  if (hash !== expected) throw Error("Wrong input revision for " + name);
  for (const row of audit.project(JSON.parse(buffer))) {
    const result = audit.inspect(row);
    if (typeof row.upstream !== "boolean") throw Error("Missing database label");
    counts[result.state][Number(row.upstream)]++;
    if ((result.state === "PASS" && !row.upstream) || (result.state === "BLOCK" && row.upstream)) {
      disagreements.push({id:row.id,task:row.task,decision:result.state,reason:result.reason});
    }
  }
}
console.log(JSON.stringify({columns:["db mismatch","db match"],counts,disagreements},null,2));
