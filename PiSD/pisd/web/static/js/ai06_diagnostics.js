(()=>{
"use strict";
const $=id=>document.getElementById(id),ack=$("ai06Ack"),start=$("ai06Start"),cancel=$("ai06Cancel"),preview=$("ai06Preview"),exportLink=$("ai06Export");
const active=new Set(["preparing","waiting_preview","measuring","finalising"]);
let state=null,busy=false,online=false,previewRun=null,timer=null,requestEpoch=0;
function draw(){
 const running=!!state&&active.has(state.state);
 start.disabled=busy||!online||running||!ack.checked||state?.cleanup_blocked===true;
 cancel.disabled=busy||!online||!running;
 ack.disabled=busy||running;
 exportLink.hidden=!online||state?.report_available!==true;
 $("ai06Progress").value=Number(state?.elapsed_seconds)||0;
 $("ai06Elapsed").textContent=state?Math.floor(state.elapsed_seconds)+" s":"—";
 $("ai06Frames").textContent=state?String(state.preview_frames_sent):"—";
 if(online&&running&&state.run_id&&state.state!=="finalising"){
  if(previewRun!==state.run_id){previewRun=state.run_id;preview.src="/api/diagnostics/ai06/preview?run_id="+encodeURIComponent(previewRun);}
  preview.hidden=false;$("ai06Idle").hidden=true;
 }else{preview.removeAttribute("src");previewRun=null;preview.hidden=true;$("ai06Idle").hidden=false;}
}
async function request(path,method="GET",body){
 const controller=new AbortController(),timeout=setTimeout(()=>controller.abort(),8000);
 try{
  const response=await fetch("/api/diagnostics/ai06/"+path,{method,cache:"no-store",signal:controller.signal,
    headers:body===undefined?{}:{"Content-Type":"application/json"},body:body===undefined?undefined:JSON.stringify(body)});
  const data=await response.json();
  if(!response.ok)throw Error(data.message||"Diagnostic request refused");
  return data;
 }finally{clearTimeout(timeout);}
}
function schedule(){clearTimeout(timer);timer=setTimeout(refresh,1000);}
async function refresh(){
 if(busy){schedule();return;}
 const epoch=++requestEpoch;
 try{const data=await request("status");if(epoch!==requestEpoch)return;state=data;online=true;$("ai06Status").textContent=data.message;}
 catch(error){if(epoch!==requestEpoch)return;online=false;$("ai06Status").textContent="Status unverified: "+error.message;}
 finally{if(epoch===requestEpoch){draw();schedule();}}
}
async function action(path,body){
 if(busy)return;busy=true;clearTimeout(timer);++requestEpoch;draw();
 try{state=await request(path,"POST",body);online=true;$("ai06Status").textContent=state.message;if(path==="start")ack.checked=false;}
 catch(error){online=false;$("ai06Status").textContent="Request outcome unverified: "+error.message;}
 finally{busy=false;draw();schedule();}
}
ack.addEventListener("change",draw);
start.addEventListener("click",event=>{if(event.isTrusted&&!start.disabled)action("start",{stationary_motor_power_isolated:ack.checked});});
cancel.addEventListener("click",event=>{if(event.isTrusted&&!cancel.disabled)action("cancel",{});});
preview.addEventListener("error",()=>{$("ai06Status").textContent="Live preview unavailable; benchmark will refuse missing preview evidence.";});
window.addEventListener("pagehide",()=>{clearTimeout(timer);preview.removeAttribute("src");});
draw();refresh();
})();
