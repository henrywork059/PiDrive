"use strict";
const assert=require("node:assert/strict"),fs=require("node:fs"),path=require("node:path");
const source=fs.readFileSync(path.join(__dirname,"../pisd/web/static/js/ai_mode.js"),"utf8");
const start=source.indexOf("    if (els.aiManualDrivePad) {\n      els.aiManualDrivePad.addEventListener('pointerdown'"),end=source.indexOf("    if (els.aiAssistPad) {",start);
assert.ok(start>=0&&end>start);
const clearStart=source.indexOf("  function clearManualDrivePointer()"),clearEnd=source.indexOf("  async function stopFullManualDrive(",clearStart);
assert.ok(clearStart>=0&&clearEnd>clearStart);
function fixture(){
 const handlers={},events=[],claims=[],capture=new Set();
 const pad={addEventListener:(k,v)=>handlers[k]=v,setPointerCapture:id=>capture.add(id),
  hasPointerCapture:id=>capture.has(id),releasePointerCapture:id=>capture.delete(id)};
 const state={armed:false,failCapture:false};
 const original=pad.setPointerCapture;
 pad.setPointerCapture=id=>{if(state.failCapture)throw Error("lost");original(id);};
 const reset=new Function("els","document","window","state","events","claims",
  'let unified=true,manualDriveDragging=false,manualDrivePointerId=null,virtualNeutralReleasePending=false,lastReadinessStatus={},readinessOffline=false;'+
  'const manualDrivePanelActive=()=>true,fullManualOutputEnabled=()=>state.armed,setManualDriveKnob=()=>{},updateManualDriveStatus=()=>{},pointerToManualDrive=e=>events.push(["position",e.pointerId]),sendFullManualDrive=()=>events.push(["send"]);'+
  source.slice(clearStart,clearEnd)+
  'const stopFullManualDrive=(reason,routine=false)=>{clearManualDrivePointer();events.push(["stop",routine,reason]);};'+source.slice(start,end)+';return clearManualDrivePointer;')(
  {aiManualDrivePad:pad},{body:{dataset:{pisdV17:"ai"}}},{PiSDV17DriveAuthority:{request:e=>claims.push(e.pointerId)}},state,events,claims);
 const fire=(type,id=1,extra={})=>handlers[type]({type,pointerId:id,isTrusted:true,isPrimary:true,button:0,preventDefault(){},...extra});
 return {state,events,claims,capture,fire,reset};
}
const f=fixture();
f.fire("pointerdown",1,{isTrusted:false});assert.equal(f.claims.length,0);
f.fire("pointerdown");assert.deepEqual(f.claims,[1]);assert.deepEqual(f.events,[]);
f.state.armed=true;f.fire("pointermove");assert.deepEqual(f.events,[],"held first input is not replayed after grant");
f.fire("pointerup");f.fire("pointerdown",2);assert.deepEqual(f.events,[["position",2],["send"]]);
f.fire("pointerdown",3);f.fire("pointermove",3);f.fire("pointermove",2,{isTrusted:false});f.fire("pointerup",3);
assert.equal(f.events.length,2,"foreign/synthetic events cannot send or finish current drag");
f.fire("pointermove",2);assert.equal(f.events.length,4);
f.fire("pointerup",2);assert.deepEqual(f.events.at(-1),["stop",true,"ai-manual-drag-release"]);assert.equal(f.capture.size,0);
f.fire("pointerdown",4);f.fire("pointercancel",4,{isTrusted:false});assert.deepEqual(f.events.at(-1),["stop",false,"ai-manual-drag-release"]);
f.fire("pointerdown",5);f.fire("lostpointercapture",5);assert.deepEqual(f.events.at(-1),["stop",false,"ai-manual-pointer-capture-lost"]);
const before=f.events.length;f.state.failCapture=true;f.fire("pointerdown",6);assert.equal(f.events.length,before);
f.state.failCapture=false;f.fire("pointerdown",7);f.reset();const after=f.events.length;f.fire("pointermove",7);assert.equal(f.events.length,after);
assert.equal(f.capture.size,0);
console.log("V17 fresh pointer ownership and cancellation passed");
