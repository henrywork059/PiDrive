/* Isolated V17 driving candidate. One geometry engine, no fallback.
 * Inputs come from confirmed runtime status and decoded image dimensions.
 * No network, motor, recording, or configuration writes. */
(function(root){
  "use strict";
  const blank={surfacePath:"",leftPath:"",rightPath:"",centerPath:""};
  const valid=c=>[c?.steering,c?.throttle].every(x=>typeof x==="number"&&Number.isFinite(x)&&Math.abs(x)<=1);
  function project(status,image,command,now=Date.now()){
    const unavailable=reason=>({...blank,visible:false,ok:false,movingReverse:false,opacity:0,reason});
    if(status?.runtime_mode!=="emulator"||status.hardware_requested!==false||
       status.motor?.hardware_enabled!==false)return unavailable("Isolated emulator required");
    if(!valid(command))return unavailable("Command unavailable");
    const camera=status.camera, profile=status.settings?.manual_drive?.physical_overlay;
    const age=now-Date.parse(camera?.last_frame_at||"");
    if(camera?.running!==true||!Number.isFinite(age)||age< -1000||age>2500)return unavailable("Camera frame unavailable or stale");
    if(camera.scaler_crop!=null||camera.hflip||camera.vflip)return unavailable("Unsupported cropped or flipped camera");
    const G=root.PiSDPhysicalGeometry;
    if(!G)return unavailable("Physical V1 engine unavailable");
    const g=G.geometry(profile,image?.naturalWidth,image?.naturalHeight,command.steering,command.throttle,status.motor,camera);
    if(!g.ok)return unavailable(g.reason);
    const p=G.paths(g);
    const visible=profile.opacity>0&&Boolean(p.center||p.left||p.right||p.surface);
    return {surfacePath:p.surface,leftPath:p.left,rightPath:p.right,centerPath:p.center,
            visible,ok:true,movingReverse:g.state==="reverse",opacity:profile.opacity,
            reason:g.state==="center_only"?"Centreline only":visible?"Estimated guide; not measured motion":g.state==="forward"?"Guide outside image or hidden":"Forward guide hidden: "+g.state};
  }
  root.PiSDV17PhysicalDriving={project,valid};
})(typeof window!=="undefined"?window:globalThis);
