"use strict";
const assert=require("node:assert/strict"),fs=require("node:fs"),path=require("node:path");
const source=fs.readFileSync(path.join(__dirname,"../pisd/web/static/js/ai_mode.js"),"utf8");
const start=source.indexOf("  // One controller owns the unified mode transaction.");
const end=source.indexOf("  enforceFullScaleThrottleRanges();",start);
assert.ok(start>=0&&end>start);
const code=source.slice(start,end);
const deferred=()=>{let resolve;const promise=new Promise(r=>resolve=r);return {resolve,promise};};
function fixture({modelReady=true,recordingState="idle"}={}){
  const handlers={},document={body:{dataset:{}},hidden:false,addEventListener(){},getElementById:()=>({})};
  const response=data=>({ok:true,json:async()=>data});
  const apply=deferred(),entered=deferred(),notices=[];
  let stops=0,starts=0,claims=0,cancellations=0,mode="steering_and_throttle",generation=0,active=false;
  const status=()=>({ok:true,ai_recording_transition:{state:recordingState,message:recordingState==="failed"?"Recording finalisation failed.":""},ai:{running:active,drive_output_enabled:active,model_ready:modelReady,settings:{output_mode:mode}},settings:{ai_mode:{output_mode:mode}},motor:{manual_lease_active:false,last_intended_left:0,last_intended_right:0,last_left:0,last_right:0},camera:{running:true,frame_seq:1},safety:{latched:false},runtime_mode:"emulator",hardware_requested:false});
  const transition={generation:()=>generation,pause:async()=>{generation++;document.body.dataset.pisdV17Transition="confirmed";return true;},spaceStop:async()=>{stops++;generation++;active=false;document.body.dataset.pisdV17Transition=stops===1?"failed":"confirmed";return stops!==1;}};
  const window={addEventListener:(k,fn)=>{handlers[k]=fn;},PiSDV17Transition:transition,
    PiSDV17TransitionFactory:{neutralAck:d=>d.ai.running===false&&d.ai.drive_output_enabled===false},
    PiSDV17DriveAuthority:{request:async()=>{claims++;return true;}},
    PiSDV17ManualPrediction:{stop(){},cancelTransition(){cancellations++;}}};
  const fetch=async (url,options)=>{
    if(url==="/api/settings?layout=v17")return response({ok:true,settings:{ai_mode:{output_mode:mode}}});
    if(url==="/api/settings/apply"){
      entered.resolve();await apply.promise;
      mode=JSON.parse(options.body).changes["ai_mode.output_mode"];
      return response({ok:true,settings:{ai_mode:{output_mode:mode}}});
    }
    throw Error(url);
  };
  new Function("window","document","refreshStatus","startAI","driveConfirmationEnabled","els","fetch","AbortController","setTimeout","clearTimeout","renderOperatingReadiness",
    'let unified=true,unifiedModeEpoch=0,unifiedStopEpoch=0,unifiedModeBusy=false,v17AIActionPending=null,lastReadinessStatus={},readinessOffline=false;const unifiedModeNames=new Set(["steering_and_throttle","steering_only","steering_manual_throttle"]);'+code)(
    window,document,async()=>status(),async()=>{starts++;active=true;return status();},()=>true,{aiPreviewFrame:{dataset:{previewMode:"live"}}},fetch,class{signal={};abort(){}},()=>1,()=>{},()=>{});
  return {window,document,handlers,transition,entered,apply,notices,starts:()=>starts,claims:()=>claims,stops:()=>stops,cancellations:()=>cancellations,
    click:()=>window.PiSDV17UnifiedDrive.toggle({isTrusted:true},"steering_only",(...v)=>notices.push(v))};
}
(async()=>{
  const f=fixture(),task=f.click();
  await f.entered.promise;
  f.handlers["pisd:space-stop"]();assert.equal(await f.transition.spaceStop(),false);
  f.apply.resolve();await task;
  assert.equal(f.stops(),1,"failed explicit emergency STOP must not be automatically retried");
  assert.equal(f.document.body.dataset.pisdV17Transition,"failed");
  assert.equal(f.starts(),0);assert.equal(f.claims(),0);assert.equal(f.cancellations(),1);
  assert.ok(f.notices.some(([text,tone])=>tone==="error"&&text.includes("Cancelled")));
  await f.click();assert.equal(f.starts(),0);assert.equal(f.stops(),1);
  const g=fixture(),normal=g.click();await g.entered.promise;g.apply.resolve();await normal;
  assert.equal(g.starts(),1);assert.equal(g.claims(),1);assert.equal(g.stops(),0);assert.equal(g.cancellations(),0);
  const missing=fixture({modelReady:false});
  await missing.click();
  assert.equal(missing.starts(),0);assert.equal(missing.claims(),0);assert.equal(missing.cancellations(),1);
  assert.ok(missing.notices.some(([message,tone])=>tone==="error"&&message.includes("Load a ready AI model")));
  const failed=fixture({recordingState:"failed"});
  await failed.click();
  assert.equal(failed.starts(),0);assert.equal(failed.claims(),0);assert.equal(failed.cancellations(),1);
  assert.ok(failed.notices.some(([message,tone])=>tone==="error"&&message.includes("Recording finalisation failed")));
  const b=fixture(),blur=b.click();await b.entered.promise;b.handlers.blur();b.apply.resolve();await blur;
  assert.equal(b.starts(),0);assert.equal(b.claims(),0);assert.equal(b.cancellations(),1);assert.equal(b.stops(),1,"other interrupted transactions retain cleanup");
  console.log("Unified activation emergency STOP cancellation and cleanup passed");
})().catch(error=>{console.error(error);process.exitCode=1;});
