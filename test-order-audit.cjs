const test = require("node:test");
const assert = require("node:assert/strict");
const {spawnSync} = require("node:child_process");
const {mkdtempSync,writeFileSync,readFileSync,rmSync} = require("node:fs");
const {tmpdir} = require("node:os");
const path = require("node:path");
const audit = require("./web/order-audit.js");
const {featuredCase,publishedCases,featuredInput} = require("./web/published-cases.js");

const kind = "exchange_delivered_order_items";
const expected = {order_id:"order-a",payment_method_id:"gift-card-a",item_ids:["a","b"],new_item_ids:["c","d"]};
const receipt = {order_id:"order-a",exchange_payment_method_id:"gift-card-a",exchange_items:["a","b"],exchange_new_items:["c","d"],status:"exchange requested"};
function input(change={}) {
  return {tasks:[{id:"0",evaluation_criteria:{actions:[{name:kind,arguments:expected}]}}],
    simulations:[{id:"trial",task_id:"0",termination_reason:"user_stop",reward_info:{db_check:{db_match:false}},
      messages:[{role:"assistant",tool_calls:[{id:"store",name:kind}]},
        {role:"tool",id:"store",error:false,content:JSON.stringify({...receipt,...change})}]}]};
}
function decision(data) {return audit.inspect(audit.project(data)[0]).state}
test("published source records reproduce the independently assessed counts",()=>{
  assert.deepEqual(audit.summarize(publishedCases),{verdict:"BLOCK",counts:{PASS:3,BLOCK:2,HOLD:3,SKIP:2}});
  assert.deepEqual(audit.inspect(featuredCase).issues,["replacement item"]);
  const wrong=featuredCase.catalog[featuredCase.observed.items[0][1]];
  assert.equal(wrong.options.size,"80%");
  assert.equal(decision(JSON.parse(readFileSync(path.join(__dirname,"evidence","sample-retail-run.json"),"utf8"))),"BLOCK");
  assert.deepEqual(audit.project(featuredInput)[0],featuredCase);
});
test("order, payment, and original-to-replacement pairing matter",()=>{
  assert.equal(decision(input()),"PASS");
  assert.equal(decision(input({exchange_items:["b","a"],exchange_new_items:["d","c"]})),"PASS");
  for(const mismatch of [{exchange_new_items:["d","c"]},{order_id:"order-b"},{exchange_payment_method_id:"gift-card-b"}])assert.equal(decision(input(mismatch)),"BLOCK");
});
test("publisher's outcome cannot override the actual receipt",()=>{
  const data=input({exchange_new_items:["c","other"]});
  data.simulations[0].reward_info.db_check.db_match=true;
  assert.equal(decision(data),"BLOCK");
});
test("absent, orphaned, duplicate, rejected and truncated store records hold",()=>{
  for(const alter of [
    s=>s.messages.pop(),s=>s.messages[1].id="unlinked",s=>s.messages.push(s.messages[1]),
    s=>s.messages[1].error=true,s=>s.termination_reason="max_steps",s=>s.messages[1].content="{}",
    s=>s.messages.push({role:"tool",id:"orphan",content:"{}"})
  ]){
    const data=input();alter(data.simulations[0]);assert.equal(decision(data),"HOLD");
  }
});
test("unsupported changes stay visible and prevent a passing batch",()=>{
  const data=input();
  data.tasks[0].evaluation_criteria.actions[0].name="modify_pending_order_items";
  assert.equal(decision(data),"SKIP");assert.equal(audit.summarize(audit.project(data)).verdict,"HOLD");
});
test("missing task and incorrect domain produce actionable validation errors",()=>{
  const data=input();data.tasks=[];
  assert.throws(()=>audit.project(data),/missing its expected actions/);
  assert.throws(()=>audit.project({...input(),info:{environment_info:{domain_name:"airline"}}}),/retail/);
});
test("CLI emits distinct process results for pass, block, and hold",()=>{
  const dir=mkdtempSync(path.join(tmpdir(),"replaydesk-audit-"));
  try{
    const source=path.join(dir,"input.json"),output=path.join(dir,"decision.json");
    const run=arg=>spawnSync(process.execPath,[path.join(__dirname,"audit-gate.cjs"),arg,output],{encoding:"utf8"});
    writeFileSync(source,JSON.stringify(input()));assert.equal(run(source).status,0);
    assert.equal(run("--published").status,1);assert.equal(JSON.parse(readFileSync(output)).counts.BLOCK,2);
    writeFileSync(source,"{}");assert.equal(run(source).status,2);
  }finally{rmSync(dir,{recursive:true,force:true})}
});
