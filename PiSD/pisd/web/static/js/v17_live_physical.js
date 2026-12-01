/* Pure visual adapter: emulator or explicitly opted-in experimental physical
 * observations. This is not a measured-motion or production cutover claim. */
(function(root){
  "use strict";
  function eligible(status,hardwarePreview=false){
    const m=status?.motor,cam=status?.camera,ai=status?.ai_mode||status?.ai;
    if(status?.runtime_mode==="emulator"&&status.hardware_requested===false&&
      m?.adapter==="emulator"&&m.hardware_enabled===false&&m.hardware_requested===false)return true;
    // Hardware observations must identify real adapters and confirmed output.
    // A GPIO or Picamera2 fallback is not a physical observation. No motor
    // command or authority can be issued by this purely visual helper.
    return hardwarePreview===true&&status?.runtime_mode==="hardware"&&status.hardware_requested===true&&
      status.emulator===null&&m?.adapter==="rpigpio"&&m.hardware_requested===true&&m.hardware_enabled===true&&
      m.adapter_output_confirmed===true&&m.neutral_unconfirmed===false&&m.actuator_fault_latched===false&&
      m.actuator_lifecycle_fault===false&&status.safety?.latched===false&&ai?.camera_frame_fault_latched===false&&
      cam?.hardware_enabled===true&&cam.backend==="picamera2"&&cam.running===true&&
      ["request","array"].includes(cam.last_capture_source);
  }
  // Cache key contains only inputs that affect projection, not timestamps,
  // diagnostic counters or per-command motor output fields.
  function key(status,w,h,command,confirmed=false,hardwarePreview=false){
    const p=status?.settings?.manual_drive?.physical_overlay,cam=status?.camera,m=status?.motor||{};
    const motorKeys=["steering_direction","steering_mode","allow_pivot_turn","steer_mix","min_inside_speed","left_max_speed","left_bias","right_max_speed","right_bias","left_direction","right_direction"];
    return JSON.stringify([eligible(status,hardwarePreview),hardwarePreview===true,w,h,p,cam?.hflip,cam?.vflip,cam?.scaler_crop,command?.steering,command?.throttle,
      confirmed?["confirmed",Object.keys(m.last_command||{}).length===0,command?.left_intended,command?.right_intended,m.last_intended_left,m.last_intended_right,m.last_left,m.last_right,m.manual_lease_active,m.last_error_code,status?.safety?.latched,(status?.ai_mode||status?.ai)?.camera_frame_fault_latched,(status?.ai_mode||status?.ai)?.drive_output_enabled]:motorKeys.map(k=>m[k])]);
  }
  function project(status,w,h,command,confirmed=false,hardwarePreview=false){
    const empty={surface:"",left:"",right:"",center:""};
    if(!eligible(status,hardwarePreview))return {ok:false,paths:empty,reason:hardwarePreview===true?"Experimental physical guide unavailable: real camera or confirmed motor state unavailable":"Physical V1 live view requires emulator or explicit experimental hardware preview"};
    const p=status.settings?.manual_drive?.physical_overlay,cam=status.camera;
    if(!p||!cam||!root.PiSDPhysicalGeometry||!command||
       ![command.steering,command.throttle].every(x=>typeof x==="number"&&Number.isFinite(x)&&Math.abs(x)<=1))
      return {ok:false,paths:empty,reason:"Calibration or command unavailable"};
    if(cam.hflip!==false||cam.vflip!==false||cam.scaler_crop!==null)
      return {ok:false,paths:empty,reason:"Camera crop/flip unsupported"};
    let g;
    if(confirmed){
      const m=status.motor,ai=status.ai_mode||status.ai;
      const valid=x=>typeof x==="number"&&Number.isFinite(x)&&Math.abs(x)<=1;
      const fail=reason=>({ok:false,paths:empty,reason});
      if(status.safety?.latched===true||ai?.camera_frame_fault_latched===true||
         ["PISD-MOT-003","PISD-MOT-004","PISD-MOT-009"].includes(m.last_error_code))
        return fail("Motor or safety fault; command unavailable");
      let left=command.left_intended,right=command.right_intended;
      if(!valid(left)||!valid(right)){
        // A pristine runtime has no last_command. Reference requires explicit
        // neutral readback and no active drive; never infer zeros from missing data.
        if(Object.keys(m.last_command||{}).length!==0||command.steering!==0||command.throttle!==0||
           m.manual_lease_active!==false||ai?.drive_output_enabled!==false||
           !["last_left","last_right","last_intended_left","last_intended_right"].every(k=>m[k]===0))
          return fail("Acknowledged logical wheel outputs unavailable");
        left=right=0;
      }
      if(!valid(m.last_intended_left)||!valid(m.last_intended_right)||
         Math.abs(left-m.last_intended_left)>1e-8||Math.abs(right-m.last_intended_right)>1e-8)
        return fail("Motor command and wheel readback disagree");
      g=root.PiSDPhysicalGeometry.confirmedGeometry(p,w,h,command.throttle,left,right,cam);
    }else{
      g=root.PiSDPhysicalGeometry.calibrationGeometry(p,w,h,command.steering,command.throttle,status.motor,cam);
    }
    return {...g,paths:root.PiSDPhysicalGeometry.paths(g),opacity:g.ok?p.opacity:0};
  }
  root.PiSDV17LivePhysical={eligible,project,key};
})(typeof window!=="undefined"?window:globalThis);
