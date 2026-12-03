"use strict";
const assert=require("node:assert/strict");
const fs=require("node:fs");
const path=require("node:path");
const source=fs.readFileSync(path.join(__dirname,"../pisd/web/static/js/v17_cockpit.js"),"utf8");
const start=source.indexOf("  if(predict){"),end=source.indexOf("\n  if(!manual){",start);
assert.ok(start>=0&&end>start);
const code=source.slice(start,end);
const physicalCalibrationGuard=source.match(/const physicalCalibrationUnavailable=[^;]+;/)[0];
const transition=require("../pisd/web/static/js/v17_transition.js");
function fixture(marker=null){
  function element(){
    const attrs={},classes=new Set(),handlers={},children=[];
    return {attrs,classes,handlers,children,dataset:{},style:{},hidden:false,disabled:false,
      classList:{add:k=>classes.add(k),remove:k=>classes.delete(k)},
      setAttribute(k,v){attrs[k]=String(v);if(k==="hidden")this.hidden=true;},
      getAttribute:k=>attrs[k],toggleAttribute(k,v){if(v)this.setAttribute(k,"");else{delete attrs[k];if(k==="hidden")this.hidden=false;}},
      addEventListener:(k,v)=>handlers[k]=v,append:e=>children.push(e),after:()=>{},
      querySelectorAll:()=>children,querySelector:()=>children[0],offsetWidth:44};
  }
  const predict=element(),frame=element(),image=element(),cameraNotice=element(),stop=element();
  frame.dataset.previewMode="live";frame.querySelector=()=>element();
  const storage=new Map(marker===null?[]:[["pisd.v17.visual-prediction.return",marker]]);
  const sessionStorage={getItem:k=>storage.get(k)??null,setItem:(k,v)=>storage.set(k,v),removeItem:k=>storage.delete(k)};
  const win={handlers:{},PiSDV17TransitionFactory:transition,addEventListener(k,v){this.handlers[k]=v;}};
  const doc={body:{dataset:{}},hidden:false,createElement:element,createElementNS:element,addEventListener(){}};
  let id=0,requests=0;const timers=new Map();
  const durations=new Map();
  const timer=(fn,ms)=>{timers.set(++id,fn);durations.set(id,ms);return id;};
  new Function("predict","frame","image","cameraNotice","window","document","manual","unified","byId","MutationObserver","setTimeout","clearTimeout","fetch","AbortController","hardwarePreview","sessionStorage",physicalCalibrationGuard+"\n"+code)(
    predict,frame,image,cameraNotice,win,doc,false,true,()=>stop,class{observe(){}disconnect(){}},timer,k=>{timers.delete(k);durations.delete(k);},()=>{requests++;return new Promise(()=>{});},class{signal={};abort(){}},false,sessionStorage);
  return {predict,win,doc,frame,image,stop,timers,durations,storage,requests:()=>requests,click:(trusted=true)=>predict.handlers.click({isTrusted:trusted})};
}
const state=(ai={})=>({ok:true,camera:{running:true},safety:{latched:false},motor:{manual_lease_active:false,last_intended_left:0,last_intended_right:0,last_left:0,last_right:0},ai_mode:{running:false,drive_output_enabled:false,manual_visual_epoch:1,model_ready:false,model_id:null,...ai}});
const model=(epoch=1)=>state({model_ready:true,model_id:"candidate.onnx",manual_visual_epoch:epoch});
let f=fixture();
f.win.PiSDV17ManualPrediction.observe(state(),false);
assert.equal(f.predict.disabled,false);
f.click(false);assert.equal(f.predict.classes.has("v17-refused-glow"),false);
f.click();assert.ok(f.predict.classes.has("v17-refused-glow"));assert.match(f.predict.title,/no AI model deployed/);
assert.equal(f.requests(),0);assert.equal(f.predict.attrs["aria-pressed"],"false");
assert.equal(f.win.PiSDV17ManualPrediction.isActive(),false);assert.equal(f.timers.size,1);
assert.deepEqual([...f.durations.values()],[2000]);
assert.equal(f.predict.attrs["aria-busy"],"false");
const icon=f.predict.children[0];assert.equal(icon.attrs.viewBox,"0 0 100 100");assert.equal(icon.attrs["stroke-width"],"3.5");
assert.equal(icon.children.filter(x=>x.attrs.r==="4").length,4);
f.click();assert.equal(f.timers.size,1);
f.win.PiSDV17ManualPrediction.observe(state(),false);assert.ok(f.predict.classes.has("v17-refused-glow"));
for(const fn of [...f.timers.values()])fn();assert.equal(f.predict.classes.has("v17-refused-glow"),false);
f.click();f.stop.handlers.click();assert.equal(f.predict.classes.has("v17-refused-glow"),false);
assert.equal(f.timers.size,0);assert.equal(f.requests(),0);
// No new visual sample is authorized while STOP is pending.
f.win.PiSDV17ManualPrediction.observe(model(),false);f.click();assert.equal(f.requests(),0);
f.win.PiSDV17ManualPrediction.completeStop(state(),true);
f.win.PiSDV17ManualPrediction.observe(state({model_ready:true,model_id:""}),false);f.click();
assert.equal(f.requests(),0);assert.ok(f.predict.classes.has("v17-refused-glow"));
f.win.PiSDV17ManualPrediction.observe(state({model_ready:true,model_id:"candidate.onnx"}),false);
f.click();assert.equal(f.requests(),1);assert.equal(f.predict.classes.has("v17-refused-glow"),false);
assert.equal(f.win.PiSDV17ManualPrediction.isActive(),true);
assert.equal(f.predict.dataset.v17PredictionMotion,"pending");assert.equal(f.predict.attrs["aria-busy"],"true");
assert.deepEqual([...f.durations.values()],[1500]); // existing timeout, not extended to animation length
f.stop.handlers.click();
assert.equal(f.predict.dataset.v17PredictionMotion,"idle");assert.equal(f.predict.attrs["aria-busy"],"false");
assert.equal(f.win.PiSDV17ManualPrediction.isActive(),false);
// Option A retains explicit display intent, never actuator authority.
assert.equal(f.predict.attrs["aria-pressed"],"true");
f.win.PiSDV17ManualPrediction.observe(model(2),false);
assert.equal(f.requests(),1);
f.win.PiSDV17ManualPrediction.completeStop(model(2),true);
assert.equal(f.requests(),1); // ACK itself does not start sampling
f.win.PiSDV17ManualPrediction.observe(model(2),false);
assert.equal(f.requests(),2);
assert.equal(f.win.PiSDV17ManualPrediction.isActive(),true);
f.stop.handlers.click();assert.equal(f.win.PiSDV17ManualPrediction.isActive(),false);
f.win.PiSDV17ManualPrediction.completeStop(model(3),false);
f.win.PiSDV17ManualPrediction.observe(model(3),false);
assert.equal(f.requests(),2);
assert.equal(f.predict.attrs["aria-pressed"],"false");
f=fixture();
f.win.PiSDV17ManualPrediction.observe(model(),false);
f.stop.handlers.click();
f.win.PiSDV17ManualPrediction.completeStop(model(2),true);
f.win.PiSDV17ManualPrediction.observe(model(2),false);
assert.equal(f.requests(),0); // no intent, no automatic restart
f.click();assert.equal(f.requests(),1);
f.stop.handlers.click();
const moving=model(3);moving.motor.last_left=.2;
f.win.PiSDV17ManualPrediction.completeStop(moving,true);
f.win.PiSDV17ManualPrediction.observe(model(3),false);
assert.equal(f.requests(),1);
assert.equal(f.predict.attrs["aria-pressed"],"false");
f.click();assert.equal(f.requests(),2);
f.stop.handlers.click();f.win.PiSDV17ManualPrediction.cancelStop();
f.win.PiSDV17ManualPrediction.observe(model(4),false);
assert.equal(f.requests(),2);
assert.equal(f.predict.attrs["aria-pressed"],"false");
// Normal contextual neutral transitions clear worker timestamps too; a
// historical error cannot be mistaken for a new worker inference fault.
f=fixture();f.win.PiSDV17ManualPrediction.observe(model(),false);f.click();
const running=model(2);running.ai_mode.running=true;running.ai_mode.drive_output_enabled=true;
f.win.PiSDV17ManualPrediction.observe(running,false);
f.doc.body.dataset.v17AIActivationPending="true";
const stopped=model(3);stopped.ai_mode.last_error="Earlier error";stopped.ai_mode.loop_consecutive_failures=0;
stopped.motor.neutral_unconfirmed=true;
f.win.PiSDV17ManualPrediction.observe(stopped,false);
assert.equal(f.predict.attrs["aria-pressed"],"true");assert.equal(f.requests(),1);
delete f.doc.body.dataset.v17AIActivationPending;
stopped.motor.neutral_unconfirmed=false;
f.win.PiSDV17ManualPrediction.observe(stopped,false);
assert.equal(f.requests(),2);
f.win.PiSDV17ManualPrediction.observe(running,false);
const fault=model(4);fault.ai_mode.last_error="AI prediction failed";fault.ai_mode.loop_consecutive_failures=1;
f.win.PiSDV17ManualPrediction.observe(fault,false);
assert.equal(f.requests(),2);assert.equal(f.predict.attrs["aria-pressed"],"false");
assert.match(f.predict.title,/worker inference failed/);
f=fixture();f.win.PiSDV17ManualPrediction.observe(model(),false);f.click();
f.win.PiSDV17ManualPrediction.cancelTransition();
f.win.PiSDV17ManualPrediction.observe(model(2),false);
assert.equal(f.requests(),1);assert.equal(f.predict.attrs["aria-pressed"],"false");
f=fixture();f.win.PiSDV17ManualPrediction.observe(state(),true);f.click();
assert.match(f.predict.title,/connection not confirmed/);assert.equal(f.requests(),0);
f=fixture();f.doc.body.dataset.v17AIOutputOpen="true";f.win.PiSDV17ManualPrediction.observe(state(),false);assert.equal(f.predict.disabled,true);
const marker=JSON.stringify({phase:"return",modelId:"candidate.onnx"});
f=fixture(marker);f.win.PiSDV17ManualPrediction.observe(model(),false);
assert.equal(f.requests(),1);assert.equal(f.storage.size,0);
f=fixture(marker);f.win.PiSDV17ManualPrediction.observe(state({model_ready:true,model_id:"other.onnx"}),false);
assert.equal(f.requests(),0);assert.equal(f.predict.attrs["aria-pressed"],"false");
f=fixture(marker);const nonneutral=model();nonneutral.motor.last_left=.2;
f.win.PiSDV17ManualPrediction.observe(nonneutral,false);
assert.equal(f.requests(),0);assert.equal(f.predict.attrs["aria-pressed"],"false");
f=fixture(JSON.stringify({phase:"settings",modelId:"candidate.onnx"}));f.win.PiSDV17ManualPrediction.observe(model(),false);
assert.equal(f.requests(),0);assert.equal(f.storage.size,0);
f=fixture();f.win.PiSDV17ManualPrediction.observe(model(),false);f.click();f.win.PiSDV17ManualPrediction.rememberSettingsReturn();
assert.deepEqual(JSON.parse(f.storage.get("pisd.v17.visual-prediction.return")),{phase:"settings",modelId:"candidate.onnx"});
console.log("V17 prediction refusal fixture passed");
