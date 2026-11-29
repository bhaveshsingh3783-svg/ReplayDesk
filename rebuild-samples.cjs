const fs=require("node:fs");
const path=require("node:path");

function minimize(data) {
  const exchange = "exchange_delivered_order_items";
  const returns = "return_delivered_order_items";
  const known = new Set([exchange, returns]);
  const taskMap = new Map(data.tasks.map(task => [String(task.id), task]));
  const aliases = new Map();
  function alias(value, category) {
    if (typeof value !== "string") return value;
    const key = category + "/" + value;
    if (!aliases.has(key)) aliases.set(key, category + "-" + (aliases.size + 1));
    return aliases.get(key);
  }
  function orderFields(record, fields) {
    const copy = {};
    if (!record || typeof record !== "object") return copy;
    for (const field of fields) {
      if (!(field in record)) continue;
      if (field === "order_id") copy[field] = alias(record[field], "order");
      else if (field.includes("payment_method")) copy[field] = alias(record[field], "payment");
      else copy[field] = record[field];
    }
    return copy;
  }
  const tasks = data.tasks.map(task => ({
    id: task.id,
    evaluation_criteria: {actions: task.evaluation_criteria.actions.map(action => ({
      name: action.name,
      arguments: known.has(action.name) ? orderFields(action.arguments, ["order_id","item_ids","new_item_ids","payment_method_id"]) : {}
    }))}
  }));
  const simulations = data.simulations.map(sim => {
    const names = new Map();
    const ids = new Set();
    const task = taskMap.get(String(sim.task_id));
    for (const action of task.evaluation_criteria.actions) {
      for (const id of [...(action.arguments?.item_ids || []), ...(action.arguments?.new_item_ids || [])]) ids.add(id);
    }
    for (const message of sim.messages) {
      if (message.role === "assistant") for (const call of message.tool_calls || []) names.set(call.id,call.name);
      if (message.role !== "tool" || !known.has(names.get(message.id))) continue;
      let record;
      try { record=JSON.parse(message.content) } catch { continue }
      for (const field of ["exchange_items","exchange_new_items","return_items"]) {
        for (const id of record?.[field] || []) ids.add(id);
      }
    }
    const messages = [];
    for (const m of sim.messages) {
      if (m.role === "assistant" && m.tool_calls?.length) {
        messages.push({role:"assistant",tool_calls:m.tool_calls.map(c=>({id:c.id,name:c.name}))});
      } else if (m.role === "tool") {
        const name = names.get(m.id);
        let record;
        try {record = JSON.parse(m.content)} catch {record=null}
        let content = null;
        if (known.has(name)) content = orderFields(record,["order_id","status","exchange_items","exchange_new_items","return_items","return_payment_method_id","exchange_payment_method_id"]);
        if (name === "get_product_details" && record?.variants) {
          const variants = Object.entries(record.variants).filter(([id])=>ids.has(id)).map(([id,item])=>[id,{options:item.options}]);
          content = {name:record.name,variants:Object.fromEntries(variants)};
        }
        messages.push({id:m.id,role:"tool",error:m.error,content:JSON.stringify(content)});
      }
    }
    return {id:sim.id,task_id:sim.task_id,duration:sim.duration,termination_reason:sim.termination_reason,
      reward_info:{db_check:{db_match:sim.reward_info?.db_check?.db_match ?? null}},messages};
  });
  return {info:{environment_info:{domain_name:"retail"},agent_info:{llm:data.info.agent_info.llm}},tasks,simulations};
}

function render(one,ten) {
  return "/* Minimized public tau2 retail records. See README for pinned sources. */\n"+
    "const retailChecker=typeof module!==\"undefined\"&&module.exports?require(\"./order-audit.js\"):OrderAudit;\n"+
    "const featuredInput="+JSON.stringify(one)+";\nconst batchInput="+JSON.stringify(ten)+";\n"+
    "const [featuredCase]=retailChecker.project(featuredInput);\nconst publishedCases=retailChecker.project(batchInput);\n"+
    "if(typeof module!==\"undefined\"&&module.exports)module.exports={featuredCase,publishedCases,featuredInput,batchInput};\n";
}

if(require.main===module){
  const [onePath,tenPath]=process.argv.slice(2);
  if(!onePath||!tenPath)throw Error("Pass the original one-trial and ten-trial results files.");
  const read=file=>minimize(JSON.parse(fs.readFileSync(file,"utf8")));
  const one=read(onePath),ten=read(tenPath);
  fs.writeFileSync(path.join(__dirname,"web","published-cases.js"),render(one,ten));
  fs.writeFileSync(path.join(__dirname,"evidence","sample-retail-run.json"),JSON.stringify(one,null,2)+"\n");
}
