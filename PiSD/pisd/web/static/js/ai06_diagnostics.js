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
 $("ai06Results").hidden=!state?.summary;
 const s=state?.summary||{},lat=s.inference_latency||{},age=s.frame_capture_age_ms||{};
 const fmt=(v,unit="")=>Number.isFinite(v)?v.toFixed(2)+unit:"Unknown";
 const metrics=[["Inference average",fmt(lat.mean_ms," ms")],["Median",fmt(lat.median_ms," ms")],
 ["P95",fmt(lat.p95_ms," ms")],["P99",fmt(lat.p99_ms," ms")],["Maximum",fmt(lat.max_ms," ms")],
 ["Fresh inference FPS",fmt(s.inference_fps)],["Camera FPS",fmt(s.camera_fps)],["Preview server FPS",fmt(s.preview_server_fps)],
 ["Recording FPS",fmt(s.recording_observed_fps)],["Recorded frames",fmt(s.recorded_frames)],
 ["Camera dropped / empty",fmt(s.camera_dropped_or_empty)],["Frame age P95",fmt(age.p95_ms," ms")],
 ["Process CPU",fmt(s.process_cpu_percent,"%")],["Peak sampled RSS",fmt(Number.isFinite(s.peak_observed_rss_bytes)?s.peak_observed_rss_bytes/1048576:null," MiB")],
 ["Maximum sampled temperature",fmt(s.max_observed_temperature_c," °C")]];
 $("ai06Metrics").replaceChildren(...metrics.map(([label,value])=>{const div=document.createElement("div"),dt=document.createElement("dt"),dd=document.createElement("dd");dt.textContent=label;dd.textContent=value;div.append(dt,dd);return div;}));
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
function schedule(){clearTimeout(timer);if(!online||active.has(state?.state))timer=setTimeout(refresh,1000);}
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
cancel.addEventListener("click",event=>{if(event.isTrusted&&!cancel.disabled)action("cancel",{run_id:state.run_id});});
$("ai06Refresh").addEventListener("click",event=>{if(event.isTrusted&&!busy){clearTimeout(timer);refresh();}});
preview.addEventListener("error",()=>{$("ai06Status").textContent="Live preview unavailable; benchmark will refuse missing preview evidence.";});
window.addEventListener("pagehide",()=>{clearTimeout(timer);preview.removeAttribute("src");});
draw();refresh();
})();
