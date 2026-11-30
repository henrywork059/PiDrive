"use strict";
const assert=require("node:assert/strict"),fs=require("node:fs"),path=require("node:path");
const source=fs.readFileSync(path.join(__dirname,"../pisd/web/static/js/ai_mode.js"),"utf8");
const start=source.indexOf("  function v17ReadinessPeriod("),end=source.indexOf("  function renderOperatingReadiness(",start);
assert.ok(start>=0&&end>start);
const neutral={safety:{latched:false},ai:{running:false,drive_output_enabled:false,camera_frame_fault_latched:false},motor:{manual_lease_active:false,last_left:0,last_right:0,last_intended_left:0,last_intended_right:0},recording:{running:false},camera:{running:true,frame_seq:2}};
let now=0,requests=0;
const fixture={document:{body:{dataset:{}}},els:{aiEnableMotor:{checked:false}},window:{PiSDV17ManualPrediction:{isActive:()=>false,hasPending:()=>false}},performance:{now:()=>now}};
const controller=new Function("document","els","window","performance","pollOperatingReadiness","initial",
  'let lastReadinessPollAt=-Infinity,lastReadinessStatus=initial,readinessOffline=false,manualDriveDragging=false,manualDriveKeyboardThrottle=0,manualDriveKeyboardSteering=0,recordingRunning=false;'+source.slice(start,end)+
  ';return {period:v17ReadinessPeriod,tick:tickUnifiedReadiness,mark:()=>lastReadinessPollAt=performance.now(),set:(status,offline=false)=>{lastReadinessStatus=status;readinessOffline=offline;}};'
)(fixture.document,fixture.els,fixture.window,fixture.performance,()=>{requests++;controller.mark();},neutral);
const period=controller.period;
assert.equal(period(neutral,false,false),1400);
assert.equal(period(neutral,true,false),500);
assert.equal(period(neutral,false,true),500);
for(const [k,v] of Object.entries(neutral)){
  assert.equal(period({...neutral,[k]:null},false,false),500,k);
}
for(const [group,field,value] of [["safety","latched",true],["ai","running",true],["ai","drive_output_enabled",true],["ai","camera_frame_fault_latched",true],["motor","manual_lease_active",true],["motor","last_left",.2],["motor","last_right",null],["motor","last_intended_left",.2],["motor","last_intended_right","0"],["recording","running",true],["camera","running",false],["camera","frame_seq",0]]){
  assert.equal(period({...neutral,[group]:{...neutral[group],[field]:value}},false,false),500,field);
}
controller.tick();assert.equal(requests,1);
now=500;controller.tick();assert.equal(requests,1);
now=1399;controller.tick();assert.equal(requests,1);
now=1400;controller.tick();assert.equal(requests,2);
now=1900;fixture.els.aiEnableMotor.checked=true;controller.tick();assert.equal(requests,3);
fixture.els.aiEnableMotor.checked=false;
now=2400;fixture.window.PiSDV17ManualPrediction.isActive=()=>true;controller.tick();assert.equal(requests,4);
fixture.window.PiSDV17ManualPrediction.isActive=()=>false;
now=2900;fixture.document.body.dataset.pisdV17Transition="failed";controller.tick();assert.equal(requests,5);
delete fixture.document.body.dataset.pisdV17Transition;
now=3400;controller.set(neutral,true);controller.tick();assert.equal(requests,6);
controller.set(neutral);
now=3899;controller.tick();assert.equal(requests,6);
now=4800;controller.tick();assert.equal(requests,7);
assert.match(source,/if \(readinessPollBusy \|\| statusTimer \|\| document\.hidden \|\| unifiedModeBusy\) return;/);
assert.match(source,/else window\.setInterval\(pollOperatingReadiness,1400\)/);
console.log("Confirmed-idle and activity-sensitive readiness pacing passed");
