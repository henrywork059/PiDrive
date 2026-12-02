"use strict";
const assert=require("node:assert/strict");
require("../pisd/web/static/js/physical_overlay_geometry.js");
const G=globalThis.PiSDPhysicalGeometry;
const p={schema_version:1,camera_height:.22,pitch:10,horizontal_fov:80,forward_offset:.1,optical_y:.5,wheel_track:.2,corridor_width:.18,turn_correction:1,maximum_speed:.8,lookahead:2,opacity:.85};
const close=(a,b,t=1e-10)=>assert.ok(Math.abs(a-b)<=t,`${a} != ${b}`);
const straight=G.trajectory(.4,.4,p);close(straight.center.at(-1).x,0);close(straight.center.at(-1).z,.8);
const right=G.trajectory(.4,.3,p),left=G.trajectory(.3,.4,p);
for(let i=0;i<right.center.length;i++){close(right.center[i].x,-left.center[i].x);close(right.center[i].z,left.center[i].z);close(Math.hypot(right.left[i].x-right.right[i].x,right.left[i].z-right.right[i].z),p.corridor_width);}
close(right.center.at(-1).x,.35/.5*(1-Math.cos(1)));close(right.center.at(-1).z,.35/.5*Math.sin(1));
assert.equal(G.trajectory(0,0,p).state,"stationary");assert.equal(G.trajectory(.4,-.4,p).state,"pivot");assert.equal(G.trajectory(-.4,-.4,p).state,"reverse");
assert.equal(G.trajectory(.8,0,p).state,"center_only");
const g=G.geometry(p,640,480,0,.5,{});assert.ok(g.ok&&g.projected.center.length>0);
close(g.k.fx,640/(2*Math.tan(40*Math.PI/180)));close(g.k.horizon,240-g.k.fy*Math.tan(10*Math.PI/180));
for(const t of [0,.2,.7,-1])close(G.geometry(p,640,480,.2,t,{}).k.horizon,g.k.horizon);
for(const y of [0,.2,.5,.8,1]){
  const k=G.intrinsics({...p,optical_y:y},640,480);
  close(k.topAngle,Math.atan(y*480/k.fy)*180/Math.PI);
  close(k.bottomAngle,Math.atan((1-y)*480/k.fy)*180/Math.PI);
  close(k.verticalFov,k.topAngle+k.bottomAngle);
}
const extreme=G.geometry({...p,wheel_track:.02,lookahead:10,turn_correction:5,maximum_speed:5},640,480,1,1,{});
assert.equal(extreme.state,"center_only");assert.ok(extreme.truncated);
close(extreme.previewAngle,Math.PI/2);assert.ok(extreme.angle>1000);
assert.equal(extreme.projected.surface.length,0);
for(let i=1;i<extreme.center.length;i++)assert.ok(Math.abs(extreme.center[i].theta-extreme.center[i-1].theta)<=Math.PI/192+1e-12);
assert.equal(G.geometry(p,640,480,0,-.5,{}).projected.center.length,0);
assert.equal(G.geometry(p,640,480,0,.5,{}, {scaler_crop:[0,0,640,480]}).ok,false);
assert.equal(G.geometry(p,640,480,0,.5,{}, {hflip:true}).ok,false);
assert.equal(G.geometry({...p,camera_height:NaN},640,480,0,.5,{}).ok,false);
assert.deepEqual(G.paths(G.geometry(p,1280,960,0,.5,{})),G.paths(g));
let count=0;
for(const pitch of [-45,0,80])for(const fov of [10,80,150])for(const offset of [-2,0,2])for(const wh of [[426,240],[640,480],[390,844]])for(const s of [-1,0,1])for(const t of [-1,0,1]){
  const r=G.geometry({...p,pitch,horizontal_fov:fov,forward_offset:offset},...wh,s,t,{allow_pivot_turn:true});
  assert.ok(r.ok);assert.ok(!/NaN|Infinity/.test(JSON.stringify(G.paths(r))));
  assert.ok(Math.abs(r.previewAngle)<=Math.PI/2+1e-12);
  assert.deepEqual(G.paths(r),G.paths(G.geometry({...p,pitch,horizontal_fov:fov,forward_offset:offset},...wh,s,t,{allow_pivot_turn:true})));
  for(const q of [...r.projected.center.flat(),...r.projected.left.flat(),...r.projected.right.flat(),...r.projected.surface]){
    assert.ok(Number.isFinite(q.x)&&Number.isFinite(q.y)&&q.z>=.01-1e-9);
    assert.ok(q.x>=-1e-7&&q.x<=wh[0]+1e-7&&q.y>=-1e-7&&q.y<=wh[1]+1e-7);
  }count++;
}
console.log("Physical V1 analytic, clipping, scale and extreme cases:",count);

/* Owner's calibration-only visibility contract; original strict API above
   must still pass without changes to its stationary/pivot/centre-only rules. */
for(const [s,t,motor] of [[0,0,{}],[1,0,{allow_pivot_turn:true}],[0,.05,{}],[1,1,{}],[-1,1,{}],[1,1,{allow_pivot_turn:true}]]){
  const q=G.calibrationGeometry(p,640,480,s,t,motor);
  assert.ok(q.ok);
  if(q.previewKind==="unavailable"){
    assert.ok(q.v>0&&q.referenceReason==="Trajectory outside camera view");
    assert.equal(G.paths(q).surface,"");
  }else{
    assert.ok(G.paths(q).surface,JSON.stringify({s,t,motor,kind:q.previewKind}));
    assert.ok(["trajectory","reference"].includes(q.previewKind));
  }
}
assert.equal(G.calibrationGeometry(p,640,480,0,0,{}).previewKind,"reference");
assert.equal(G.calibrationGeometry(p,640,480,0,-.05,{}).previewKind,"reverse");
assert.equal(G.paths(G.calibrationGeometry(p,640,480,0,-.05,{})).surface,"");
assert.equal(G.calibrationGeometry({...p,pitch:-45,horizontal_fov:10},640,480,0,0,{}).previewKind,"unavailable");
assert.equal(G.calibrationGeometry(p,640,480,0,0,{}, {hflip:true}).ok,false);
const tight=G.calibrationGeometry({...p,wheel_track:.1,corridor_width:.4,forward_offset:0,camera_height:.05},640,480,1,1,{});
assert.equal(tight.previewKind,"trajectory");assert.ok(tight.projected.surfaceParts.length>0);
assert.ok(tight.groundParts.length>1);
for(const part of tight.projected.surfaceParts){
  const signed=part.reduce((a,q,i)=>{const n=part[(i+1)%part.length];return a+q.x*n.y-q.y*n.x;},0);
  assert.ok(signed>0);
}
let previewCount=0;
for(const pitch of [-45,0,10,80])for(const fov of [10,80,150])for(const offset of [-2,0,2])for(const wh of [[426,240],[640,480],[390,844]])for(const s of [-1,0,1])for(const t of [-1,0,.05,1]){
  const q=G.calibrationGeometry({...p,pitch,horizontal_fov:fov,forward_offset:offset},...wh,s,t,{allow_pivot_turn:true});
  assert.ok(q.ok);
  assert.ok(!/NaN|Infinity/.test(JSON.stringify(G.paths(q))));
  if(t<0)assert.equal(G.paths(q).surface,"");
  if(q.previewKind==="reference"||q.previewKind==="trajectory")assert.ok(G.paths(q).surface);
  for(const pt of [...q.projected.center.flat(),...q.projected.left.flat(),...q.projected.right.flat(),...(q.projected.surfaceParts||[]).flat()]){
    assert.ok(Number.isFinite(pt.x)&&Number.isFinite(pt.y)&&pt.z>=.01-1e-9);
    assert.ok(pt.x>=-1e-7&&pt.x<=wh[0]+1e-7&&pt.y>=-1e-7&&pt.y<=wh[1]+1e-7);
  }
  previewCount++;
}
console.log("Calibration-only corridor visibility cases:",previewCount);

/* Live acknowledged outputs are not a second invocation of the motor mixer. */
require("../pisd/web/static/js/v17_live_physical.js");
const Live=globalThis.PiSDV17LivePhysical;
const cmd={steering:.5,throttle:.4,left_intended:.6,right_intended:.2};
const status={runtime_mode:"emulator",hardware_requested:false,settings:{manual_drive:{physical_overlay:p}},
  camera:{hflip:false,vflip:false,scaler_crop:null},ai_mode:{drive_output_enabled:false},
  motor:{adapter:"emulator",hardware_enabled:false,hardware_requested:false,steering_mode:"arcade_mix",
    steer_mix:1,last_command:cmd,last_intended_left:.6,last_intended_right:.2,last_left:.6,last_right:.2}};
const observed=Live.project(status,640,480,cmd,true),hypothetical=Live.project(status,640,480,cmd);
assert.ok(observed.ok&&hypothetical.ok);assert.ok(observed.omega>0&&hypothetical.omega<0);
close(observed.omega,(.6-.2)*p.maximum_speed/p.wheel_track*p.turn_correction);
assert.deepEqual(observed.paths,G.paths(G.confirmedGeometry(p,640,480,.4,.6,.2,status.camera)));
const changed={...status,motor:{...status.motor,steer_mix:0,left_bias:-.2,left_direction:-1}};
assert.deepEqual(Live.project(changed,640,480,cmd,true).paths,observed.paths);
assert.equal(Live.key(changed,640,480,cmd,true),Live.key(status,640,480,cmd,true));
const other={...cmd,left_intended:.2,right_intended:.6};
const changedPair={...status,motor:{...status.motor,last_command:other,last_intended_left:.2,last_intended_right:.6}};
assert.ok(Live.project(changedPair,640,480,other,true).omega<0);
assert.ok(Live.key(changedPair,640,480,other,true)!==Live.key(status,640,480,cmd,true));
assert.equal(Live.project(status,640,480,other,true).ok,false);
assert.equal(Live.project(status,640,480,{steering:.5,throttle:.4},true).ok,false);
assert.equal(Live.project({...status,safety:{latched:true}},640,480,cmd,true).ok,false);
assert.equal(Live.project({...status,motor:{...status.motor,last_error_code:"PISD-MOT-004"}},640,480,cmd,true).ok,false);
const neutral={...status,motor:{...status.motor,last_command:{},manual_lease_active:false,last_intended_left:0,last_intended_right:0,last_left:0,last_right:0}};
assert.equal(Live.project(neutral,640,480,{steering:0,throttle:0},true).previewKind,"reference");
assert.equal(Live.project({...neutral,motor:{...neutral.motor,last_left:undefined}},640,480,{steering:0,throttle:0},true).ok,false);
assert.equal(G.geometry(p,640,480,NaN,0,{}).ok,false);
assert.equal(G.confirmedGeometry(p,640,480,.4,NaN,.2).ok,false);
assert.equal(G.confirmedGeometry(p,640,480,-.001,.6,.2).previewKind,"reverse");
console.log("Confirmed logical wheel regression cases passed");

/* Resting reference respects saved geometry without a minimum-size floor. */
const restBase={...p,maximum_speed:.8,lookahead:2,corridor_width:.18};
function restProjection(q){
  const st={...neutral,settings:{manual_drive:{physical_overlay:q}}};
  const actual=Live.project(st,426,240,{steering:0,throttle:0},true);
  const preview=G.calibrationGeometry(q,426,240,0,0,st.motor,st.camera);
  assert.ok(actual.ok&&preview.ok);
  assert.equal(actual.previewKind,"reference");
  assert.deepEqual(actual.paths,G.paths(preview));
  close(actual.referenceNominalSpan,.25*q.maximum_speed*q.lookahead);
  close(actual.center.at(-1).z-actual.center[0].z,actual.referenceNominalSpan);
  for(let i=0;i<actual.left.length;i++)close(actual.right[i].x-actual.left[i].x,q.corridor_width);
  return actual;
}
const baselineRest=restProjection(restBase);
for(const q of [{...restBase,lookahead:.1},{...restBase,lookahead:.2},{...restBase,maximum_speed:.01,lookahead:.05},{...restBase,camera_height:.8,lookahead:.1},{...restBase,corridor_width:.36}]){
  const result=restProjection(q);
  assert.ok(result.paths.surface!==baselineRest.paths.surface);
  const st={...neutral,settings:{manual_drive:{physical_overlay:q}}};
  assert.ok(Live.key(st,426,240,{steering:0,throttle:0},true)!==Live.key({...neutral,settings:{manual_drive:{physical_overlay:restBase}}},426,240,{steering:0,throttle:0},true));
}
const shortRest=restProjection({...restBase,lookahead:.1});
const longerRest=restProjection({...restBase,lookahead:.2});
assert.ok(shortRest.paths.surface!==longerRest.paths.surface);
const movingRest=G.calibrationGeometry(restBase,426,240,0,.4,{});
close(movingRest.center.at(-1).z,.64);
assert.ok(movingRest.previewKind==="trajectory");
assert.ok(movingRest.projected.surfaceParts.length);
assert.equal(G.confirmedGeometry(restBase,426,240,-.4,-.4,-.4).previewKind,"reverse");
console.log("Rest reference sensitivity and saved calibration parity passed");

/* Never substitute an off-screen moving trajectory with a stationary strip. */
const slow=G.calibrationGeometry(restBase,426,240,0,.05,{});
assert.equal(slow.previewKind,"unavailable");
assert.equal(slow.referenceReason,"Trajectory outside camera view");
close(slow.center.at(-1).z,.08);
assert.equal(G.paths(slow).surface,"");
assert.equal(G.confirmedGeometry(restBase,426,240,.05,.05,.05).previewKind,"unavailable");
const interval=G.forwardGroundInterval(restBase,G.intrinsics(restBase,426,240));
assert.ok(interval.near>restBase.forward_offset&&interval.far===Infinity);
const nearCamera=G.groundToCamera({x:0,z:interval.near},restBase);
const intr=G.intrinsics(restBase,426,240);
close(intr.cy+intr.fy*nearCamera.y/nearCamera.z,240,1e-8);
for(const throttle of [.4,.6,1]){
  const cmd={steering:0,throttle,left_intended:throttle,right_intended:throttle};
  const st={...status,motor:{...status.motor,steering_mode:"turn_rate",last_command:cmd,last_intended_left:throttle,last_intended_right:throttle,last_left:throttle,last_right:throttle},settings:{manual_drive:{physical_overlay:restBase}}};
  const actual=Live.project(st,426,240,cmd,true);
  assert.equal(actual.previewKind,"trajectory");
  assert.deepEqual(actual.paths,G.paths(G.calibrationGeometry(restBase,426,240,0,throttle,st.motor,st.camera)));
  close(actual.center.at(-1).z,throttle*restBase.maximum_speed*restBase.lookahead);
  for(const patch of [{corridor_width:.36},{maximum_speed:1.2},{lookahead:3}]){
    const changed={...st,settings:{manual_drive:{physical_overlay:{...restBase,...patch}}}};
    const next=Live.project(changed,426,240,cmd,true);
    assert.ok(next.paths.surface!==actual.paths.surface);
    assert.ok(Live.key(st,426,240,cmd,true)!==Live.key(changed,426,240,cmd,true));
  }
}
console.log("Off-frame distinction, visible-ground interval and moving saved-setting sensitivity passed");

/* Compact rest guide: full calibrated width, quarter-speed horizon. */
close(baselineRest.referenceNominalSpan,.4);
close(baselineRest.center.at(-1).z-baselineRest.center[0].z,.4);
for(const changes of [{maximum_speed:.4},{maximum_speed:1.6},{lookahead:1},{lookahead:4},{corridor_width:.09},{corridor_width:.36},{pitch:15},{horizontal_fov:65},{camera_height:.35},{optical_y:.6}]){
  const q={...restBase,...changes},actual=restProjection(q);
  assert.ok(actual.paths.surface!==baselineRest.paths.surface,JSON.stringify(changes));
}
// A pure camera-forward translation shifts the first visible ground and
// entire reference in axle coordinates, not its camera-relative pixels.
const shifted=restProjection({...restBase,forward_offset:.2});
close(shifted.center[0].z-baselineRest.center[0].z,.1);
assert.deepEqual(shifted.paths,baselineRest.paths);
const clippedParams={...restBase,pitch:70,lookahead:10,maximum_speed:5};
const clipped=G.calibrationGeometry(clippedParams,426,240,0,0,{});
assert.equal(clipped.previewKind,"reference");
close(clipped.referenceNominalSpan,12.5);
assert.ok(clipped.center.at(-1).z-clipped.center[0].z<clipped.referenceNominalSpan);
assert.equal(G.confirmedGeometry(restBase,426,240,-.2,-.2,-.2).previewKind,"reverse");
const pivot=G.confirmedGeometry(restBase,426,240,0,.4,-.4);
assert.equal(pivot.previewKind,"reference");
close(pivot.referenceNominalSpan,.4);
console.log("Compact rest-reference span and calibration sensitivity passed");

/* Experimental physical observations: identical equations, explicit opt-in,
   strict adapter identity, truthful unknown output, no actual hardware. */
const hardware={...status,runtime_mode:"hardware",hardware_requested:true,emulator:null,
  safety:{latched:false},ai_mode:{...status.ai_mode,camera_frame_fault_latched:false},
  camera:{...status.camera,hardware_enabled:true,backend:"picamera2",running:true,last_capture_source:"request"},
  motor:{...status.motor,adapter:"rpigpio",hardware_requested:true,hardware_enabled:true,adapter_output_confirmed:true,
    neutral_unconfirmed:false,actuator_fault_latched:false,actuator_lifecycle_fault:false}};
assert.equal(Live.eligible(hardware),false);
assert.equal(Live.eligible(hardware,"true"),false);
assert.equal(Live.project(hardware,640,480,cmd,true).ok,false);
assert.equal(Live.eligible(hardware,true),true);
assert.deepEqual(Live.project(hardware,640,480,cmd,true,true).paths,observed.paths);
assert.deepEqual(Live.project(hardware,640,480,cmd,false,true).paths,hypothetical.paths);
assert.equal(Live.eligible({...hardware,camera:{...hardware.camera,last_capture_source:"array"}},true),true);
const refusals=[{...hardware,runtime_mode:"basic_simulation"},{...hardware,hardware_requested:false},
  {...hardware,emulator:{}},{...hardware,motor:{...hardware.motor,adapter:"simulation"}},
  {...hardware,motor:{...hardware.motor,hardware_enabled:false}},{...hardware,motor:{...hardware.motor,hardware_requested:false}},
  {...hardware,motor:{...hardware.motor,adapter_output_confirmed:false}},
  {...hardware,motor:{...hardware.motor,adapter_output_confirmed:undefined}},
  {...hardware,motor:{...hardware.motor,neutral_unconfirmed:true}},
  {...hardware,motor:{...hardware.motor,actuator_fault_latched:true}},
  {...hardware,motor:{...hardware.motor,actuator_lifecycle_fault:true}},
  {...hardware,camera:{...hardware.camera,hardware_enabled:false}},
  {...hardware,camera:{...hardware.camera,backend:"simulation"}},
  {...hardware,camera:{...hardware.camera,last_capture_source:"simulation"}},
  {...hardware,camera:{...hardware.camera,running:false}},
  {...hardware,safety:{latched:true}},{...hardware,safety:{}},
  {...hardware,ai_mode:{...hardware.ai_mode,camera_frame_fault_latched:true}}];
for(const bad of refusals){
  assert.equal(Live.eligible(bad,true),false);
  assert.equal(Live.project(bad,640,480,cmd,true,true).ok,false);
  assert.equal(Live.project(bad,640,480,cmd,false,true).ok,false);
  assert.ok(Live.key(bad,640,480,cmd,true,true)!==Live.key(hardware,640,480,cmd,true,true));
}
for(const camera of [{...hardware.camera,hflip:true},{...hardware.camera,vflip:true},{...hardware.camera,scaler_crop:[0,0,640,480]}]){
  assert.equal(Live.project({...hardware,camera},640,480,cmd,true,true).ok,false);
  assert.equal(Live.project({...hardware,camera},640,480,cmd,false,true).ok,false);
}
assert.equal(Live.project(hardware,640,480,other,true,true).ok,false);
console.log("Experimental physical observation parity and fail-closed cases:",refusals.length);

// D05 source attribution: only acknowledged AI motor output is dual.
// This is purely visual; no authorization, motion, or network call.
require("../pisd/web/static/js/v17_corridor_lighting.js");
const tone=globalThis.PiSDV17CorridorLighting.actualTone;
const observedManual={...hardware,ai_mode:{...hardware.ai_mode,running:false,drive_output_enabled:false,camera_frame_fault_latched:false}};
const controlled={...observedManual,ai_mode:{...observedManual.ai_mode,running:true,drive_output_enabled:true,settings:{output_mode:"steering_and_throttle"}}};
assert.equal(tone(observedManual,{control_source:"manual"}),"teal");
assert.equal(tone(observedManual,{control_source:"stopped"}),"teal");
assert.equal(tone({...observedManual,ai_mode:{...observedManual.ai_mode,running:true}},{control_source:"manual"}),"teal");
for(const mode of ["steering_and_throttle","steering_manual_throttle","steering_only"])
  assert.equal(tone({...controlled,ai_mode:{...controlled.ai_mode,settings:{output_mode:mode}}},{control_source:"ai"}),"dual");
assert.equal(tone(observedManual,{control_source:"ai"}),"unknown");
assert.equal(tone(controlled,{control_source:"manual"}),"unknown");
assert.equal(tone(controlled,{}),"unknown");
assert.equal(tone(controlled,{control_source:"other"}),"unknown");
assert.equal(tone({...controlled,ai_mode:{...controlled.ai_mode,running:false}},{control_source:"ai"}),"unknown");
assert.equal(tone({...controlled,ai_mode:{...controlled.ai_mode,settings:{output_mode:"unknown"}}},{control_source:"ai"}),"unknown");
assert.equal(tone({...controlled,safety:{latched:true}},{control_source:"ai"}),"unknown");
for(const [field,value] of [["adapter_output_confirmed",false],["neutral_unconfirmed",true],["actuator_fault_latched",true],["actuator_lifecycle_fault",true]])
  assert.equal(tone({...controlled,motor:{...controlled.motor,[field]:value}},{control_source:"ai"}),"unknown");
assert.equal(tone({...controlled,ai_mode:{...controlled.ai_mode,camera_frame_fault_latched:true}},{control_source:"ai"}),"unknown");
console.log("D05 manual/AI-control attribution and fail-closed colour cases passed");

// Curved A+B+C band and both edge highlights follow paired sampled
// boundaries (near-to-far, including a lateral bend). A flat vertical
// sweep or constant geometry cannot pass these reference checks.
const curved=globalThis.PiSDV17CorridorLighting.curvedFrames;
const nearLeft=[{x:20,y:90},{x:35,y:60},{x:75,y:25}];
const nearRight=[{x:65,y:90},{x:75,y:65},{x:90,y:30}];
const sequence=curved(nearLeft,nearRight);
for(const [key,frames] of Object.entries(sequence)){
  assert.equal(frames.length,25,key);
  assert.equal(frames[0].offset,0);
  assert.equal(frames[24].offset,1);
  assert.ok(frames[0].d!==frames[12].d&&frames[12].d!==frames[24].d,key);
  assert.ok(frames.every(f=>!/(NaN|Infinity)/.test(f.d)));
}
assert.ok(sequence.wave[0].d.includes("20.0000 90.0000"));
assert.ok(sequence.wave[0].d.includes("65.0000 90.0000"));
assert.ok(sequence.wave[12].d.includes("35.0000 60.0000"));
assert.ok(sequence.wave[12].d.includes("75.0000 65.0000"));
assert.ok(sequence.wave[24].d.includes("75.0000 25.0000"));
assert.ok(sequence.wave[24].d.includes("90.0000 30.0000"));
assert.ok(sequence.wave.every(f=>f.d.endsWith(' Z")')));
assert.notEqual(sequence.wave[12].d,sequence.waveCore[12].d);
assert.equal(curved(null,nearRight),null);
console.log("D05 curved ribbon/edge phase geometry cases passed");

// Independent clippedChains-edge effects: do not bridge missing pieces or
// suppress the other visible boundary / centerline-clippedChains energy band.
const Lights=globalThis.PiSDV17CorridorLighting;
const clippedChains=Lights.chainsFromSegments("M 10 90 L 20 80 M 20 80 L 25 70 M 40 50 L 50 40");
assert.equal(clippedChains.length,2);
assert.equal(clippedChains[0].length,3);
assert.equal(Lights.chainsFromSegments("M 1 2 Q 3 4 5 6"),null);
const sampled=clippedChains.map(Lights.resampleChain);
const splitFrames=Lights.segmentedFrames(sampled);
assert.equal(splitFrames.length,25);
assert.ok(splitFrames.every(k=>k.d.split("M ").length===3));
assert.ok(splitFrames[0].d.includes("10.0000 90.0000"));
assert.ok(splitFrames[24].d.includes("50.0000 40.0000"));
assert.notEqual(splitFrames[4].d,splitFrames[20].d);
const fallback=Lights.centerRibbonFrames(sampled);
assert.equal(fallback.wave.length,25);
assert.notEqual(fallback.wave[4].d,fallback.wave[20].d);
assert.notEqual(fallback.wave[12].d,fallback.waveCore[12].d);
assert.equal(Lights.centerRibbonFrames([]),null);
assert.equal(Lights.segmentedFrames([]),null);
console.log("D05 independent clippedChains-edge and centerline ribbon cases passed");

// D05 owner revision: synchronized 2500ms paired particles, quarter
// length trailing fade, 4000ms breathing, 5000ms curved wave.
assert.deepEqual(Lights.timing,{particle:2500,breath:4000,wave:5000,trail:.25,pairs:3});
const particleLeft=Lights.resampleChain([{x:20,y:100},{x:20,y:0}]);
const particleRight=Lights.resampleChain([{x:80,y:100},{x:80,y:0}]);
const leftParticle=Lights.particleFrames([particleLeft]),rightParticle=Lights.particleFrames([particleRight]);
assert.equal(leftParticle.head.length,49);
assert.equal(leftParticle.trails.length,4);
assert.equal(leftParticle.head[0].opacity,0);
assert.equal(leftParticle.head[48].opacity,0);
for(let k=0;k<49;k++){
  assert.equal(leftParticle.head[k].offset,rightParticle.head[k].offset);
  assert.equal(leftParticle.head[k].opacity,rightParticle.head[k].opacity);
  const coordinates=d=>[...d.matchAll(/([-\d.]+) ([-\d.]+)/g)].map(m=>[Number(m[1]),Number(m[2])]);
  const l=coordinates(leftParticle.head[k].d),r=coordinates(rightParticle.head[k].d);
  assert.deepEqual(l.map(p=>p[1]),r.map(p=>p[1]));
  assert.ok(l.every(p=>p[0]===20)&&r.every(p=>p[0]===80));
}
assert.ok(leftParticle.head[24].d.endsWith('20.0000 50.0000")'));
assert.ok(leftParticle.trails[3][24].d.includes("20.0000 75.0000"));
assert.ok(leftParticle.trails[0][24].d.endsWith('20.0000 50.0000")'));
assert.deepEqual(leftParticle.trails.map(k=>k[24].opacity),[.92,.55,.28,.09]);
assert.ok(Lights.pairDelay(0)===0);
assert.equal(Lights.pairDelay(1),-2500/3);
assert.equal(Lights.pairDelay(2),-5000/3);
assert.equal(Lights.particleFrames([]),null);
const splitParticle=Lights.particleFrames(sampled);
assert.ok(splitParticle.head.every(k=>k.d.split("M ").length===3));
assert.ok(splitParticle.trails.every(b=>b.every(k=>k.d.split("M ").length===3)));
console.log("D05 synchronized particle, trail and independent timing cases passed");
