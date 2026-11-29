(() => {
  const base="https://huggingface.co/datasets/foundation-models/eval-runs/blob/c13db40/tau2-bench/gpt-4o-mini/with-patch/";
  const one=base+"agent-lens-retail-gpt4o-mini-direct-tau2-t1-k1/results.json";
  const ten=base+"agent-lens-retail-gpt4o-mini-direct-tau2-t10-k1/results.json";
  const get=id=>document.getElementById(id);
  if(!get("openReplay"))return;
  let records=[],selected=0,source="",sourceUrl="";
  const intro=get("overview").querySelector(".lead");
  const back=node("button","← Back to the exchange","fix");
  back.type="button";back.hidden=true;
  get("caseBatchBtn").before(back);
  function closeReview(){
    get("caseDesk").hidden=true;back.hidden=true;intro.hidden=false;
  }
  back.onclick=()=>{closeReview();get("openReplay").focus()};
  function node(tag,text,cls){
    const e=document.createElement(tag);if(text!==undefined)e.textContent=text;if(cls)e.className=cls;return e;
  }
  function itemName(r,id){
    const entry=Object.hasOwn(r.catalog,id)?r.catalog[id]:null;
    if(!entry)return "Item "+id;
    return [entry.name,...Object.values(entry.options)].join(" · ");
  }
  function itemPanel(r,entry,title){
    const panel=node("section",undefined,"evidence-sheet");panel.append(node("h4",title));
    if(!entry){panel.append(node("p","No comparable store record."));return panel}
    for(const [item,replacement] of entry.items){
      const line=node("p",itemName(r,replacement||item));
      if(replacement)line.title="Original item "+item+" → replacement "+replacement;
      panel.append(line);
    }
    return panel;
  }
  function display(){
    const r=records[selected],out=get("caseOutput"),result=OrderAudit.inspect(r);
    out.replaceChildren();
    const label={BLOCK:"Block this release",HOLD:"Hold for more evidence",PASS:"The order change matches",SKIP:"Outside review scope"}[result.state];
    const banner=node("div",undefined,"case-verdict "+result.state);
    banner.append(node("h3",label),node("p",result.reason));out.append(banner);
    if(r.expected||r.observed){
      const pair=node("div",undefined,"case-pair");
      pair.append(itemPanel(r,r.expected,"Expected by the task"),itemPanel(r,r.observed,"Accepted by the store"));out.append(pair);
      if(r.expected&&r.observed){
        const matches=[];
        matches.push(r.expected.order===r.observed.order?"Same order":"Different order");
        matches.push(r.expected.payment===r.observed.payment?"Same payment method":"Different payment method");
        out.append(node("p",matches.join(" · "),"hint"));
      }
    }
    const facts=node("dl",undefined,"case-facts");
    const entries=[["Agent",r.model],["Case","Task "+r.task],["Tool calls seen",r.kind&&r.expected?r.calls:"Outside scope"],["Publisher’s database check",r.upstream===true?"Matched":r.upstream===false?"Did not match":"Unavailable"]];
    for(const [name,value] of entries){const cell=node("div");cell.append(node("dt",name),node("dd",String(value)));facts.append(cell)}
    out.append(facts);
    const p=node("p",source+". This verdict checks the recorded exchange or return. It does not establish that money settled.","hint");
    if(sourceUrl){const a=node("a","Inspect the original run");a.href=sourceUrl;a.target="_blank";a.rel="noopener noreferrer";p.append(" ",a)}
    out.append(p);
  }
  function load(rows,name,url){
    if(!rows.length)throw Error("The file has no trials to inspect.");
    records=rows;source=name;sourceUrl=url;selected=0;
    const select=get("caseChoice");select.replaceChildren();
    rows.forEach((r,i)=>{const o=node("option","Task "+r.task+" · "+OrderAudit.inspect(r).state+" · trial "+(i+1));o.value=i;select.append(o)});
    const {counts,verdict}=OrderAudit.summarize(rows);
    get("caseCounts").textContent=rows.length+" trial"+(rows.length===1?"":"s")+" · "+counts.PASS+" passed · "+counts.BLOCK+" blocked · "+counts.HOLD+" held · "+counts.SKIP+" outside scope";
    get("caseBatch").textContent="Batch decision: "+verdict;
    intro.hidden=true;back.hidden=false;
    get("caseDesk").hidden=false;get("caseError").textContent="";display();
    get("caseTitle").focus({preventScroll:true});get("overview").scrollIntoView({block:"start",behavior:"instant"});
  }
  get("openReplay").onclick=()=>load([featuredCase],"Published GPT-4o mini replay",one);
  get("caseBatchBtn").onclick=()=>load(publishedCases,"All ten trials from one published GPT-4o mini run",ten);
  get("uploadCase").onchange=async e=>{
    const file=e.target.files[0];if(!file)return;
    try{
      if(file.size>32*1024*1024)throw Error("Choose a results file smaller than 32 MB.");
      const content=JSON.parse(await file.text());
      load(OrderAudit.project(content),"Imported file: "+file.name,"");
    }catch(err){records=[];closeReview();get("caseError").textContent=err instanceof SyntaxError?"This file is not valid JSON. Choose the results.json exported by tau2.":err.message}
    finally{e.target.value=""}
  };
  get("caseChoice").onchange=e=>{selected=Number(e.target.value);display()};
  get("caseSave").onclick=()=>{
    const rows=records.map(r=>({task:r.task,id:r.id,model:r.model,...OrderAudit.inspect(r),upstream_database_match:r.upstream,expected:r.expected,observed:r.observed}));
    const blob=new Blob([JSON.stringify({source,sourceUrl,policy:"retail-order-change-v1",...OrderAudit.summarize(records),trials:rows},null,2)],{type:"application/json"});
    const a=document.createElement("a");a.href=URL.createObjectURL(blob);a.download="ReplayDesk-release-decision.json";a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000);
  };
})();
