"use strict";
const assert=require("node:assert/strict");
const fs=require("node:fs");
const path=require("node:path");
const source=fs.readFileSync(path.join(__dirname,"../pisd/web/static/js/v17_cockpit.js"),"utf8");
const start=source.indexOf("  if(predict){"),end=source.indexOf("\n  if(!manual){",start);
assert.ok(start>=0&&end>start);
const code=source.slice(start,end);
function fixture(){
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
  const win={handlers:{},addEventListener(k,v){this.handlers[k]=v;}};
  const doc={body:{dataset:{}},hidden:false,createElement:element,createElementNS:element,addEventListener(){}};
  let id=0,requests=0;const timers=new Map();
  const durations=new Map();
  const timer=(fn,ms)=>{timers.set(++id,fn);durations.set(id,ms);return id;};
  new Function("predict","frame","image","cameraNotice","window","document","manual","unified","byId","MutationObserver","setTimeout","clearTimeout","fetch","AbortController",code)(
    predict,frame,image,cameraNotice,win,doc,false,true,()=>stop,class{observe(){}disconnect(){}},timer,k=>{timers.delete(k);durations.delete(k);},()=>{requests++;return new Promise(()=>{});},class{signal={};abort(){}});
  return {predict,win,doc,frame,image,stop,timers,durations,requests:()=>requests,click:(trusted=true)=>predict.handlers.click({isTrusted:trusted})};
}
const state=(ai={})=>({camera:{running:true},ai_mode:{running:false,drive_output_enabled:false,manual_visual_epoch:1,model_ready:false,model_id:null,...ai}});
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
f=fixture();
f.win.PiSDV17ManualPrediction.observe(state({model_ready:true,model_id:"candidate.onnx"}),false);
f.win.PiSDV17ManualPrediction.resumeAfterStop();
assert.equal(f.requests(),1);
assert.equal(f.win.PiSDV17ManualPrediction.isActive(),true);
f.stop.handlers.click();assert.equal(f.win.PiSDV17ManualPrediction.isActive(),false);
f=fixture();f.win.PiSDV17ManualPrediction.observe(state(),true);f.click();
assert.match(f.predict.title,/connection not confirmed/);assert.equal(f.requests(),0);
f=fixture();f.doc.body.dataset.v17AIOutputOpen="true";f.win.PiSDV17ManualPrediction.observe(state(),false);assert.equal(f.predict.disabled,true);
console.log("V17 prediction refusal fixture passed");
