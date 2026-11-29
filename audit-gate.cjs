/** Run the same evidence policy used by the web console. No npm dependencies. */
const fs=require("node:fs");
const audit=require("./web/order-audit.js");
const {featuredCase,publishedCases}=require("./web/published-cases.js");
function run(args){
  const [input,output]=args;
  if(!input||args.length>2)throw Error("Usage: node audit-gate.cjs results.json [decision.json], or use --published / --featured.");
  let rows;
  if(input==="--published")rows=publishedCases;
  else if(input==="--featured")rows=[featuredCase];
  else{
    if(fs.statSync(input).size>32*1024*1024)throw Error("Use a file smaller than 32 MB.");
    rows=audit.project(JSON.parse(fs.readFileSync(input,"utf8")));
  }
  const decision={policy:"retail-order-change-v1",...audit.summarize(rows),
    trials:rows.map(r=>({id:r.id,task:r.task,...audit.inspect(r),upstream_database_match:r.upstream}))};
  if(output)fs.writeFileSync(output,JSON.stringify(decision,null,2)+"\n");
  console.log(decision.verdict,JSON.stringify(decision.counts));
  return {PASS:0,BLOCK:1,HOLD:2}[decision.verdict];
}
try{process.exitCode=run(process.argv.slice(2))}
catch(e){
  console.error("HOLD:",e.message);
  const output=process.argv[3];
  if(output && process.argv.length===4){
    try{fs.writeFileSync(output,JSON.stringify({policy:"retail-order-change-v1",verdict:"HOLD",error:e.message},null,2)+"\n")}
    catch(writeError){console.error(writeError.message)}
  }
  process.exitCode=2;
}
