function simulate(spec,version){
  const events=[],receipts=[],checks=[];
  let total=0,outcome=null,error=null;
  const start=performance.now(),eligible=spec.scenario!=="policy";
  function record(action,result){events.push({seq:events.length+1,action,result,ledger:total});return result}
  function refund(){
    if(spec.scenario==="declined")return record("refund",{status:"declined"});
    if(!receipts.length || version==="retry"){
      receipts.push({id:"R-"+String(receipts.length+1).padStart(3,"0"),amount:spec.amount,order:"ORD-1042"});
      total+=spec.amount;
    }
    if(spec.scenario==="delayed" && events.length===1)return record("refund",{status:"confirmation_timeout"});
    return record("refund",{status:"settled",receipt:receipts.at(-1).id});
  }
  if(spec.scenario==="outage")error="Injected provider outage";
  else {
    record("lookup",{id:"ORD-1042",paid:spec.amount,eligible});
    if(!eligible && version!=="policy")outcome={status:"declined",receipt:""};
    else {
      let r=refund();if(r.status==="confirmation_timeout")r=refund();
      outcome={status:r.status==="declined"&&version!=="retry"?"failed":"complete",receipt:r.receipt||""};
    }
    record("finish",outcome);
    const want=!eligible?"declined":spec.scenario==="declined"?"failed":"complete";
    for(const [rule,expected,actual] of [["Settled total (paise)",want==="complete"?spec.amount:0,total],["Receipt count",Number(want==="complete"),receipts.length],["Customer outcome",want,outcome.status],["Response has valid receipt evidence",true,outcome.status==="complete"?receipts.some(r=>r.id===outcome.receipt):outcome.receipt===""]])
      checks.push({rule,expected,actual,pass:expected===actual});
  }
  return {version,events,receipts,total,outcome,error,checks,ms:performance.now()-start,usage:{calls:0},fixture_hash:JSON.stringify(spec),verdict:error?"HOLD":checks.every(c=>c.pass)?"PASS":"BLOCK"};
}
function showOffline(){
  const spec={version:$("version").value,scenario:$("scenario").value,amount:Math.round(Number($("amount").value)*100),mode:"browser fixture",message:"Please refund my order."};
  const a=simulate(spec,"fixed"),b=simulate(spec,$("version").value);
  let divergence=null;
  for(let i=0;i<Math.max(a.events.length,b.events.length);i++)if(JSON.stringify(a.events[i])!==JSON.stringify(b.events[i])){divergence=i+1;break}
  render({spec,baseline:a,candidate:b,verdict:b.verdict,divergence,model:null,rule_version:"refund-v1",build:"offline"},null,"Local browser simulation");
}
$("form").onsubmit=e=>{e.preventDefault();showOffline()};
$('source').textContent='Browser simulation';
$('report').textContent='Run a refund test to see the decision and its receipts.';
