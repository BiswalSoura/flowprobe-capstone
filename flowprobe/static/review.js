"use strict";
const el = id => document.getElementById(id);
const frame = el("portal");
const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));
let latest;

function observation(doc) {
  const screen = doc.querySelector("main h1[data-screen]");
  if (!screen) throw Error("The order screen is unavailable.");
  const fields = Object.fromEntries([...doc.querySelectorAll("main [data-field]")].map(n=>[n.dataset.field,n.textContent.trim()]));
  const controls = [...doc.querySelectorAll("main [data-action]")].filter(n=>n.getClientRects().length && !n.disabled);
  return {screen:screen.dataset.screen,fields,actions:controls.map(n=>({
    key:n.dataset.action,kind:n.dataset.kind,label:n.getAttribute("aria-label")||n.textContent.trim(),
    area:n.closest("section")?.getAttribute("aria-label")||"Page navigation",value:n.tagName==="INPUT"?n.value:"",
  }))};
}
async function reset(url) {
  await new Promise((resolve,reject)=>{
    const timer=setTimeout(()=>{frame.onload=null;reject(Error("Portal load timed out."));},10000);
    frame.onload=()=>{clearTimeout(timer);frame.onload=null;resolve();};
    frame.src=url;
  });
}
async function perform(action) {
  const doc=frame.contentDocument;
  const matches=[...doc.querySelectorAll("[data-action]")].filter(n=>n.dataset.action===action.key &&
    n.dataset.kind===action.kind && n.getClientRects().length && !n.disabled);
  if(matches.length!==1) throw Error("The selected control changed.");
  const node=matches[0];
  node.classList.add("active-step");
  node.scrollIntoView({block:"nearest"});
  await sleep(450);
  if(action.kind==="fill" && node.tagName==="INPUT"){
    node.value=action.value;node.dispatchEvent(new Event("input",{bubbles:true}));
  }else if(action.kind==="click" && node.tagName==="BUTTON") node.click();
  else throw Error("Unsupported control.");
  node.classList.remove("active-step");
}
async function score(workflow,policy,budget,states){
  const response=await fetch("/api/decision",{method:"POST",headers:{"Content-Type":"application/json"},
    body:JSON.stringify({workflow,policy,budget,states}),signal:AbortSignal.timeout(12000)});
  if(!response.ok) throw Error("Workflow scoring failed ("+response.status+").");
  return response.json();
}
async function execute(url,workflow,policy,budget,recording){
  await reset(url);
  const states=[],commands=[];
  while(states.length<=budget){
    const state=observation(frame.contentDocument);
    if(recording && JSON.stringify(state)!==JSON.stringify(recording.states[states.length])) throw Error("Replay reached a different screen state.");
    states.push(state);
    const response=await score(workflow,policy,budget,states);
    if(response.result) return {result:response.result,states,commands};
    const command=response.next;
    if(recording && JSON.stringify(command)!==JSON.stringify(recording.commands[commands.length])) throw Error("Replay action diverged.");
    commands.push(command);
    if(!recording) {
      const entry=document.createElement("li");entry.textContent=command.label+(command.value?" · "+command.value:"");
      el("history").append(entry);
    }
    await perform(command);
  }
  throw Error("Run exceeded its action budget.");
}
el("setup").addEventListener("submit",async event=>{
  event.preventDefault();const form=event.currentTarget;
  const workflow=el("workflow").value,policy=el("policy").value,budget=Number(el("budget").value);
  const faulty=el("version").value==="1";
  const url="/?"+new URLSearchParams({workflow,family:"5",variant:"0",faulty:faulty?"1":"0",embedded:"1"});
  const controls=[...form.elements];
  controls.forEach(n=>n.disabled=true);frame.inert=true;latest=null;
  el("history").replaceChildren();el("assertions").textContent="";el("download").hidden=true;
  try{
    el("status").textContent="Running workflow…";
    const first=await execute(url,workflow,policy,budget,null);
    let reproduced=null;
    if(first.result.outcome==="regression"){
      el("status").textContent="Checking the recorded path again…";
      const second=await execute(url,workflow,policy,budget,first);
      reproduced=second.result.outcome==="regression" && JSON.stringify(first.result.actual)===JSON.stringify(second.result.actual);
    }
    latest={schema_version:1,run_id:crypto.randomUUID(),created_utc:new Date().toISOString(),target:"orchard-supply",target_version:"1",backend:"visible-browser",scenario:{workflow,family:5,variant:0,faulty},
      policy,budget,reproduced,...first.result};
    el("status").textContent=first.result.outcome.toUpperCase()+" · "+first.result.detail+
      (reproduced===null?"":reproduced?" Reproduced.":" Replay differed.");
    el("assertions").textContent="Expected\n"+JSON.stringify(latest.expected,null,2)+"\n\nObserved\n"+JSON.stringify(latest.actual,null,2);
    el("download").hidden=false;
  }catch(error){el("status").textContent=error.message;}
  finally{controls.forEach(n=>n.disabled=false);frame.inert=false;}
});
el("download").onclick=()=>{
  if(!latest)return;
  const url=URL.createObjectURL(new Blob([JSON.stringify(latest,null,2)],{type:"application/json"}));
  const a=document.createElement("a");a.href=url;a.download="orchard-workflow-report.json";a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
};
