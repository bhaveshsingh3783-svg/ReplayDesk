/* Shared read-only reviewer for tau2 retail records; also used by the CI command. */
const OrderAudit = (() => {
  const exchange = "exchange_delivered_order_items";
  const returns = "return_delivered_order_items";
  const supported = new Set([exchange,returns]);
  const changesStore = name => /^(exchange|return|modify|cancel|update|create)_/.test(name);
  const obj = x => x && typeof x === "object" && !Array.isArray(x);
  const identifier = x => typeof x === "string" && x.length > 0 && x.length <= 200;
  function decode(raw) {
    if (obj(raw)) return raw;
    try { const data=JSON.parse(raw); return obj(data)?data:null; } catch { return null; }
  }
  function fields(kind,record,ack){
    if(!obj(record))return null;
    const ids=ack?record[kind===exchange?"exchange_items":"return_items"]:record.item_ids;
    const next=kind===exchange?(ack?record.exchange_new_items:record.new_item_ids):[];
    const pm=ack?record[kind===exchange?"exchange_payment_method_id":"return_payment_method_id"]:record.payment_method_id;
    if(!identifier(record.order_id)||!identifier(pm)||!Array.isArray(ids)||!ids.length||!ids.every(identifier)||
       !Array.isArray(next)||!next.every(identifier)||(kind===exchange&&ids.length!==next.length))return null;
    return {order:record.order_id,payment:pm,items:ids.map((id,i)=>[id,next[i]||null])};
  }
  function catalogFrom(notes,catalog){
    if(!obj(notes?.variants))return;
    for(const [id,v] of Object.entries(notes.variants)){
      if(!obj(v)||!obj(v.options))continue;
      const options=Object.entries(v.options).filter(([,value])=>typeof value==="string").slice(0,8);
      catalog[id]={name:String(notes.name||"Item").slice(0,120),options:Object.fromEntries(options)};
    }
  }
  function project(data){
    if(!obj(data)||!Array.isArray(data.tasks)||!Array.isArray(data.simulations)||!data.simulations.length)
      throw Error("Choose a tau2 results.json file containing tasks and completed simulations.");
    const domain=data.info?.environment_info?.domain_name;
    if(domain && domain!=="retail")throw Error("Choose a retail results file. This checker covers retail exchanges and returns.");
    if(data.simulations.length>3000)throw Error("Use an export with at most 3,000 trials.");
    const tasks=new Map();
    for(const t of data.tasks){if(!obj(t)||t.id==null||tasks.has(String(t.id)))throw Error("Each expected task needs a unique identifier.");tasks.set(String(t.id),t)}
    return data.simulations.map(sim=>{
      if(!obj(sim))throw Error("A trial is missing its recorded evidence.");
      const task=tasks.get(String(sim.task_id));
      const actions=task?.evaluation_criteria?.actions;
      const writes=Array.isArray(actions)?actions.filter(x=>changesStore(x?.name)):[];
      const kind=writes.length===1 && supported.has(writes[0].name)?writes[0].name:null;
      const row={id:String(sim.id||"unidentified"),task:String(sim.task_id),kind,
        model:String(data.info?.agent_info?.llm||"Unspecified model"),duration:sim.duration,
        expected:kind?fields(kind,writes[0].arguments,false):null,observed:null,catalog:Object.create(null),
        upstream:sim.reward_info?.db_check?.db_match??null,reason:"",calls:0};
      if(!Array.isArray(actions))throw Error("Task "+sim.task_id+" is missing its expected actions.");
      if(!kind){row.reason="This trial requires a different type of order change.";return row}
      if(!row.expected){row.reason="The expected order change is incomplete.";return row}
      if(!Array.isArray(sim.messages)){row.reason="The recorded conversation is missing.";return row}
      const calls=new Map(), replies=new Set(), accepted=[];
      let incomplete=false,other=false;
      for(const msg of sim.messages){
        if(msg?.role==="assistant" && Array.isArray(msg.tool_calls)){
          for(const c of msg.tool_calls){if(!obj(c))continue;
            if(!identifier(c.id)||calls.has(c.id)){incomplete=true;continue}
            calls.set(c.id,c.name);row.calls++;
            if(changesStore(c.name)&&c.name!==kind)other=true;
          }
        }
        if(msg?.role!=="tool")continue;
        if(!calls.has(msg.id)){incomplete=true;continue}
        const name=calls.get(msg.id);const parsed=decode(msg.content);
        if(name==="get_product_details")catalogFrom(parsed,row.catalog);
        if(name!==kind)continue;
        if(replies.has(msg.id)){incomplete=true;continue}
        replies.add(msg.id);
        if(msg.error===true)continue;
        const record=fields(kind,parsed,true);
        if(!record||parsed.status!==(kind===exchange?"exchange requested":"return requested")){incomplete=true;continue}
        accepted.push(record);
      }
      if([...calls].some(([key,name])=>name===kind&&!replies.has(key)))incomplete=true;
      if(!["user_stop","agent_stop"].includes(sim.termination_reason))incomplete=true;
      if(incomplete||other||accepted.length!==1){row.reason="The trace does not establish one unambiguous store acknowledgement.";return row}
      row.observed=accepted[0];
      return row;
    });
  }
  function inspect(record){
    if(!record.kind)return {state:"SKIP",reason:record.reason};
    if(!record.expected||!record.observed)return {state:"HOLD",reason:record.reason||"Store evidence is incomplete."};
    const a=record.expected,b=record.observed;
    const key=items=>JSON.stringify(items.map(pair=>JSON.stringify(pair)).sort());
    const issues=[];
    if(a.order!==b.order)issues.push("order");
    if(a.payment!==b.payment)issues.push("payment method");
    if(key(a.items)!==key(b.items))issues.push(record.kind===exchange?"replacement item":"return item");
    return issues.length?{state:"BLOCK",reason:"The store accepted a different "+issues.join(" and ")+".",issues}:
      {state:"PASS",reason:"The recorded order, items and payment method match the expected change."};
  }
  function summarize(rows){
    const counts={PASS:0,BLOCK:0,HOLD:0,SKIP:0};
    for(const r of rows)counts[inspect(r).state]++;
    const verdict=counts.BLOCK?"BLOCK":counts.HOLD||counts.SKIP||!counts.PASS?"HOLD":"PASS";
    return {verdict,counts};
  }
  return {project,inspect,summarize};
})();
if(typeof module!=="undefined"&&module.exports)module.exports=OrderAudit;
