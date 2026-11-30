/* Pure visual adapter. Physical V1 live projection is explicitly restricted
 * to the isolated emulator candidate, not a production renderer promotion. */
(function(root){
  "use strict";
  function eligible(status){
    return status?.runtime_mode==="emulator"&&status.hardware_requested===false&&
      status.motor?.adapter==="emulator"&&status.motor.hardware_enabled===false&&status.motor.hardware_requested===false;
  }
  // Cache key contains only inputs that affect projection, not timestamps,
  // diagnostic counters or per-command motor output fields.
  function key(status,w,h,command){
    const p=status?.settings?.manual_drive?.physical_overlay,cam=status?.camera,m=status?.motor||{};
    const motorKeys=["steering_direction","steering_mode","allow_pivot_turn","steer_mix","min_inside_speed","left_max_speed","left_bias","right_max_speed","right_bias","left_direction","right_direction"];
    return JSON.stringify([eligible(status),w,h,p,cam?.hflip,cam?.vflip,cam?.scaler_crop,command?.steering,command?.throttle,motorKeys.map(k=>m[k])]);
  }
  function project(status,w,h,command){
    const empty={surface:"",left:"",right:"",center:""};
    if(!eligible(status))return {ok:false,paths:empty,reason:"Physical V1 live view is emulator-only"};
    const p=status.settings?.manual_drive?.physical_overlay,cam=status.camera;
    if(!p||!cam||!root.PiSDPhysicalGeometry||!command||
       ![command.steering,command.throttle].every(x=>typeof x==="number"&&Number.isFinite(x)&&Math.abs(x)<=1))
      return {ok:false,paths:empty,reason:"Calibration or command unavailable"};
    if(cam.hflip!==false||cam.vflip!==false||cam.scaler_crop!==null)
      return {ok:false,paths:empty,reason:"Camera crop/flip unsupported"};
    const g=root.PiSDPhysicalGeometry.calibrationGeometry(p,w,h,command.steering,command.throttle,status.motor,cam);
    return {...g,paths:root.PiSDPhysicalGeometry.paths(g),opacity:g.ok?p.opacity:0};
  }
  root.PiSDV17LivePhysical={eligible,project,key};
})(typeof window!=="undefined"?window:globalThis);
