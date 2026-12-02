"use strict";
const assert = require("node:assert/strict");
const {create, neutralAck, manualNeutralAck, physicalMotorVerified} = require("../pisd/web/static/js/v17_transition.js");
const ok = {ok:true, motor:{manual_lease_active:false,last_intended_left:0,last_intended_right:0,last_left:0,last_right:0},ai:{running:false,drive_output_enabled:false}};
const response = data => ({ok:true,json:async()=>data});
const deferred = () => {let resolve,reject;const promise=new Promise((a,b)=>{resolve=a;reject=b;});return {promise,resolve,reject};};
async function main() {
  assert(neutralAck(ok));
  const physicalMotor={...ok.motor,adapter:"rpigpio",hardware_requested:true,hardware_enabled:true,
    adapter_output_confirmed:true,neutral_unconfirmed:false,actuator_fault_latched:false,
    actuator_lifecycle_fault:false,manual_command_timed_out:false};
  const physical={...ok,motor:physicalMotor,ai:{...ok.ai,camera_frame_fault_latched:false}};
  assert(physicalMotorVerified(physicalMotor));
  assert(manualNeutralAck(physical,true));
  assert(manualNeutralAck(ok,false));
  assert(!manualNeutralAck(ok,true));
  for(const key of ["adapter_output_confirmed","neutral_unconfirmed","actuator_fault_latched","actuator_lifecycle_fault","manual_command_timed_out"]){
    assert(!manualNeutralAck({...physical,motor:{...physicalMotor,[key]:null}},true));
    assert(!manualNeutralAck({...physical,motor:{...physicalMotor,[key]:!physicalMotor[key]}},true));
  }
  assert(!manualNeutralAck({...physical,ai:{...physical.ai,camera_frame_fault_latched:true}},true));
  assert(!manualNeutralAck({...physical,motor:{...physicalMotor,last_left:.1}},true));
  for (const data of [{ok:true}, {...ok,motor:{...ok.motor,last_left:0.1}}, {...ok,motor:{...ok.motor,last_left:null}}, {...ok,ai:{...ok.ai,running:true}}, {...ok,motor:{...ok.motor,manual_lease_active:true}}]) assert(!neutralAck(data));
  let log=[], motion=deferred(), firstStop=deferred(), stopCount=0;
  const controller=create({
    fetchImpl(path){log.push(path);if(path==="/api/control/manual") return motion.promise; if(path==="/api/control/stop") return ++stopCount===1?firstStop.promise:Promise.resolve(response(ok));throw Error(path);},
    disarm:()=>log.push("disarm"), status:(s)=>log.push(s), navigate:(u)=>log.push(u),
  });
  const sent=controller.request("/api/control/manual",{method:"POST"});
  await Promise.resolve();
  const moving=controller.switchTo("/drive?mode=ai");
  await assert.rejects(controller.request("/api/control/manual",{method:"POST"}),/locked/);
  await assert.rejects(controller.request("/api/ai/start",{method:"POST"}),/locked/);
  assert.equal(await controller.switchTo("/"),false);
  firstStop.resolve(response(ok));
  await Promise.resolve();await Promise.resolve();
  assert(!log.includes("/drive?mode=ai"));
  motion.resolve(response(ok));await sent;
  assert.equal(await moving,true);
  assert.deepEqual(log,["/api/control/manual","disarm","pending","/api/control/stop","/api/control/stop","confirmed","/drive?mode=ai"]);
  const switchingStop=deferred();let concurrentStops=0,stopLog=[],stopBodies=[];
  const emergency=create({fetchImpl(path,options={}){
    stopLog.push(path);
    if(path==="/api/ai/stop") {stopBodies.push(JSON.parse(options.body));return Promise.resolve(response({ok:true,ai:{running:false,drive_output_enabled:false}}));}
    if(path==="/api/control/stop") {stopBodies.push(JSON.parse(options.body));return ++concurrentStops===1?switchingStop.promise:Promise.resolve(response(ok));}
    throw Error(path);
  },disarm:()=>stopLog.push("disarm"),status:s=>stopLog.push(s),navigate:u=>stopLog.push(u)});
  const guarded=emergency.switchTo("/settings");
  await Promise.resolve();await Promise.resolve();
  assert.equal(await emergency.spaceStop(),true);
  assert.equal(concurrentStops,2,"Space STOP must submit while guarded navigation is waiting for STOP");
  assert.deepEqual(stopLog.filter(path=>path==="/api/ai/stop"||path==="/api/control/stop"),
    ["/api/control/stop","/api/ai/stop","/api/control/stop"],"Space STOP keeps the AI-then-control endpoint order");
  assert.deepEqual(stopBodies,[
    {reason:"v17-navigation",keep_ai_preview:false},
    {reason:"space-global-stop"},
    {reason:"space-global-stop",keep_ai_preview:false},
  ]);
  assert.equal(stopLog.includes("/settings"),false);
  await assert.rejects(emergency.request("/api/ai/start",{method:"POST"}),/locked/);
  switchingStop.resolve(response(ok));
  assert.equal(await guarded,true);
  assert.equal(stopLog.at(-1),"/settings");
  const pauseStop = deferred(); let pauseControlStops=0; const pauseStatuses=[];
  const pauseRace=create({fetchImpl(path){
    if(path==="/api/control/stop") return ++pauseControlStops===1?pauseStop.promise:Promise.resolve({ok:false,json:async()=>({ok:false})});
    if(path==="/api/ai/stop") return Promise.resolve({ok:false,json:async()=>({ok:false})});
    throw Error(path);
  },disarm:()=>{},status:s=>pauseStatuses.push(s),navigate:()=>{}});
  const oldPause=pauseRace.pause();
  await Promise.resolve(); await Promise.resolve();
  assert.equal(await pauseRace.spaceStop(),false,"failed emergency STOP remains failed");
  pauseStop.resolve(response(ok));
  assert.equal(await oldPause,false,"older settings pause must not clear or confirm over emergency STOP failure");
  assert.equal(pauseStatuses.at(-1),"failed");
  const stuckMotion=deferred(); let retryStops=0;
  const retrySpace=create({motionDrainTimeoutMs:10,fetchImpl(path){
    if(path==="/api/control/manual") return stuckMotion.promise;
    if(path==="/api/ai/stop") {retryStops++;return Promise.resolve(response({ok:true,ai:{running:false,drive_output_enabled:false}}));}
    if(path==="/api/control/stop") {retryStops++;return Promise.resolve(response(ok));}
    throw Error(path);
  },disarm:()=>{},status:()=>{},navigate:()=>{}});
  const stuckCommand=retrySpace.request("/api/control/manual",{method:"POST"});
  await Promise.resolve();
  assert.equal(await retrySpace.spaceStop(),false,"unsettled motion keeps output state uncertain after bounded drain");
  assert.equal(retryStops,2);
  await assert.rejects(retrySpace.request("/api/ai/start",{method:"POST"}),/locked/);
  assert.equal(await retrySpace.spaceStop(),false,"another Space press performs a new STOP attempt while retaining uncertainty lock");
  assert.equal(retryStops,4,"retry submits fresh AI and motor STOP requests");
  stuckMotion.resolve(response(ok));
  await stuckCommand;
  log=[]; let fail=true;
  const retry=create({fetchImpl:async()=>fail?{ok:false,json:async()=>({ok:false})}:response(ok),disarm:()=>{},status:s=>log.push(s),navigate:u=>log.push(u)});
  assert.equal(await retry.switchTo("/"),false);
  assert.deepEqual(log,["pending","failed"]);
  await assert.rejects(retry.request("/api/ai/start",{method:"POST"}),/locked/);
  fail=false;assert.equal(await retry.switchTo("/"),true);
  assert.deepEqual(log,["pending","failed","pending","confirmed","/"]);
  const unknown=create({fetchImpl:async path=>{if(path==="/api/control/manual")throw Error("network");return response(ok);},disarm:()=>{},status:()=>{},navigate:()=>{throw Error("must not navigate");}});
  await assert.rejects(unknown.request("/api/control/manual",{method:"POST"}),/network/);
  assert.equal(await unknown.switchTo("/"),false);
  const token="a".repeat(64), late=deferred(), releases=[];
  const fenced=create({fenced:true,fetchImpl:async(path,options)=>{
    if(path==="/api/v17/authority/claim")return response({ok:true,authority_token:token});
    if(path==="/api/control/manual")return late.promise;
    if(path==="/api/v17/authority/release"){releases.push(options.headers["X-PiSD-Authority"]);return response({ok:true});}
    throw Error(path);
  },disarm:()=>{},status:()=>{},navigate:()=>{}});
  assert(await fenced.claim());
  const lateCommand=fenced.request("/api/control/manual",{method:"POST",body:"{}"});
  fenced.abandon();
  late.resolve(response({ok:true}));
  await assert.rejects(lateCommand,/Stale command acknowledgement/);
  assert.deepEqual(releases,[token]);
  const renewed=[];
  const renewer=create({fenced:true,fetchImpl:async(path,options)=>{
    if(path==="/api/v17/authority/claim")return response({ok:true,authority_token:token});
    if(path==="/api/control/heartbeat"){renewed.push(options.headers);return response({ok:true});}
    if(path==="/api/v17/authority/release")return response({ok:true});
    throw Error(path);
  },disarm:()=>{},status:()=>{},navigate:()=>{}});
  await assert.rejects(renewer.request("/api/control/heartbeat",{method:"POST"}),/current driving authority/);
  assert(await renewer.claim());
  await renewer.request("/api/control/heartbeat",{method:"POST",body:'{"lease_id":"fixture"}'});
  assert.deepEqual(renewed,[{"X-PiSD-V17":"1","X-PiSD-Authority":token}]);
  renewer.abandon();
  await assert.rejects(renewer.request("/api/control/heartbeat",{method:"POST"}),/current driving authority/);
  console.log("V17 transition: acknowledgement, pending drain, duplicate navigation, refusal, retry, unknown-outcome, late-success and scoped-renewal checks passed");
}
main().catch(error=>{console.error(error);process.exitCode=1;});
