/* Experimental V1: purely visual, no DOM, network, GPIO, or motor writes.
   Logical wheel command estimates are not measured wheel velocities.
   Coordinates +x right, +z forward; metres, degrees, seconds. */
(function(root){
  "use strict";
  const limits={camera_height:[.01,3],pitch:[-45,80],horizontal_fov:[10,150],forward_offset:[-2,2],optical_y:[0,1],wheel_track:[.02,3],corridor_width:[.01,3],turn_correction:[.05,5],maximum_speed:[.01,5],lookahead:[.05,10],opacity:[0,1]};
  const clamp=(v,a,b)=>Math.max(a,Math.min(b,v));
  const number=(v,f)=>typeof v==="number"&&Number.isFinite(v)?v:f;
  const rad=x=>x*Math.PI/180;
  const NEAR=.01,EPS=1e-8;
  function mapCommand(s,t,c={}){
    // Mirrored MotorService._map_drive_locked semantics; parity checked
    // against the real service, including electrical direction separately.
    s=clamp(number(s,0),-1,1)*(number(c.steering_direction,1)<0?-1:1);
    t=clamp(number(t,0),-1,1);
    const mode=c.steering_mode==="arcade_mix"?"arcade_mix":"turn_rate";
    const pivot=c.allow_pivot_turn===true||["true","1","yes","on"].includes(String(c.allow_pivot_turn).toLowerCase());
    let l,r;
    if(mode==="arcade_mix"){
      const mix=clamp(number(c.steer_mix,1),0,1);l=t-mix*s;r=t+mix*s;
    }else if(Math.abs(s)<=1e-6){l=r=t;}
    else if(pivot&&Math.abs(t)<1e-4){l=s;r=-s;}
    else {
      const f=pivot?1-2*Math.abs(s):Math.max(clamp(number(c.min_inside_speed,0),0,.95),1-Math.abs(s));
      l=s>0?t:t*f;r=s>0?t*f:t;
    }
    function tune(v,max,bias){
      v=clamp(v,-1,1);bias=clamp(number(bias,0),-.35,.35);
      if(Math.abs(v)>1e-4&&Math.abs(bias)>1e-4)v+=Math.sign(v)*bias;
      return clamp(v,-1,1)*clamp(number(max,1),0,1);
    }
    l=tune(l,c.left_max_speed,c.left_bias);r=tune(r,c.right_max_speed,c.right_bias);
    return {left:l,right:r,leftHardware:l*(number(c.left_direction,1)<0?-1:1),rightHardware:r*(number(c.right_direction,1)<0?-1:1),mode};
  }
  function validate(p,w,h){
    return p&&p.schema_version===1&&Object.entries(limits).every(([k,[a,b]])=>typeof p[k]==="number"&&Number.isFinite(p[k])&&p[k]>=a&&p[k]<=b)&&Number.isFinite(w)&&Number.isFinite(h)&&w>=1&&h>=1&&w<=16384&&h<=16384;
  }
  function intrinsics(p,w,h){
    const f=w/(2*Math.tan(rad(p.horizontal_fov)/2));
    const cy=p.optical_y*h,topAngle=Math.atan(cy/f)*180/Math.PI,bottomAngle=Math.atan((h-cy)/f)*180/Math.PI;
    return {fx:f,fy:f,cx:w/2,cy,horizon:cy-f*Math.tan(rad(p.pitch)),topAngle,bottomAngle,verticalFov:topAngle+bottomAngle,width:w,height:h};
  }
  function groundToCamera(q,p){
    const a=rad(p.pitch),z=q.z-p.forward_offset;
    return {x:q.x,y:p.camera_height*Math.cos(a)-z*Math.sin(a),z:p.camera_height*Math.sin(a)+z*Math.cos(a)};
  }
  function trajectory(vL,vR,p){
    const v=(vL+vR)/2,omega=(vL-vR)/p.wheel_track*p.turn_correction;
    const angle=omega*p.lookahead,steps=96,center=[],left=[],right=[];
    // Limit visualization to the first quarter-turn when the requested
    // horizon would wrap around. This is a provisional display restriction,
    // not a vehicle limit or validated physical threshold.
    const duration=Math.abs(angle)>Math.PI/2?Math.PI/(2*Math.abs(omega)):p.lookahead;
    for(let i=0;i<=steps;i++){
      const t=duration*i/steps,theta=omega*t;
      // Stable straight limit; 1-cos(theta) via half-angle.
      const x=Math.abs(omega)<EPS?0:2*v/omega*Math.sin(theta/2)**2;
      const z=Math.abs(omega)<EPS?v*t:v/omega*Math.sin(theta);
      const q={x,z,theta};center.push(q);
      const dx=p.corridor_width/2*Math.cos(theta),dz=-p.corridor_width/2*Math.sin(theta);
      left.push({x:x-dx,z:z-dz});right.push({x:x+dx,z:z+dz});
    }
    let state="forward";
    if(Math.abs(v)<1e-6)state=Math.abs(omega)<1e-6?"stationary":"pivot";
    else if(v<0)state="reverse";
    else if(Math.abs(angle)>Math.PI/2||Math.abs(omega)>EPS&&Math.abs(v/omega)<=p.corridor_width/2)state="center_only";
    return {v,omega,angle,duration,previewAngle:omega*duration,truncated:duration<p.lookahead,state,center,left,right};
  }
  const mix=(a,b,t)=>({x:a.x+(b.x-a.x)*t,y:a.y+(b.y-a.y)*t,z:a.z+(b.z-a.z)*t});
  function clipPolygon(points,dist){
    const result=[];if(!points.length)return result;
    let a=points[points.length-1],da=dist(a);
    for(const b of points){const db=dist(b);if((da>=0)!==(db>=0))result.push(mix(a,b,da/(da-db)));if(db>=0)result.push(b);a=b;da=db;}return result;
  }
  function clipSegment(a,b,planes){
    let lo=0,hi=1;for(const dist of planes){const da=dist(a),db=dist(b);if(da<0&&db<0)return null;if(da<0||db<0){const t=da/(da-db);if(da<0)lo=Math.max(lo,t);else hi=Math.min(hi,t);}}
    return lo<=hi?[mix(a,b,lo),mix(a,b,hi)]:null;
  }
  function project(q,k){return {x:k.cx+k.fx*q.x/q.z,y:k.cy+k.fy*q.y/q.z,z:q.z};}
  // Clip in camera space (near plane and perspective frustum) before division.
  function planes(k){return [q=>q.z-NEAR,q=>k.fx*q.x+k.cx*q.z,q=>(k.width-k.cx)*q.z-k.fx*q.x,q=>k.fy*q.y+k.cy*q.z,q=>(k.height-k.cy)*q.z-k.fy*q.y];}
  function projectedLine(points,p,k){
    const q=points.map(x=>groundToCamera(x,p)),out=[],ps=planes(k);
    for(let i=1;i<q.length;i++){const seg=clipSegment(q[i-1],q[i],ps);if(seg)out.push(seg.map(x=>project(x,k)));}
    return out;
  }
  const validUnit=x=>typeof x==="number"&&Number.isFinite(x)&&Math.abs(x)<=1;
  function wheelGeometry(p,w,h,t,command,camera={}){
    if(!validate(p,w,h))return {ok:false,reason:"Invalid or unsupported physical V1 calibration"};
    if(camera.scaler_crop!=null||camera.hflip||camera.vflip)return {ok:false,reason:"ROI or flipped camera unsupported: use legacy until calibrated intrinsics are available"};
    if(!validUnit(t)||!validUnit(command?.left)||!validUnit(command?.right))return {ok:false,reason:"Invalid command"};
    const k=intrinsics(p,w,h),g=trajectory(command.left*p.maximum_speed,command.right*p.maximum_speed,p);
    if(t<-.02)g.state="reverse";
    const forward=g.state==="forward",visible=forward||g.state==="center_only";
    const center=visible?projectedLine(g.center,p,k):[],left=forward?projectedLine(g.left,p,k):[],right=forward?projectedLine(g.right,p,k):[];
    let polygon=forward?[...g.left,...g.right.slice().reverse()].map(x=>groundToCamera(x,p)):[];
    for(const plane of planes(k))polygon=clipPolygon(polygon,plane);
    const surface=polygon.map(q=>project(q,k));
    return {ok:true,k,command,...g,projected:{center,left,right,surface},estimated:true};
  }
  function geometry(p,w,h,s,t,motor,camera={}){
    if(!validUnit(s)||!validUnit(t))return {ok:false,reason:"Invalid command"};
    return wheelGeometry(p,w,h,t,mapCommand(s,t,motor),camera);
  }
  // Calibration preview only. Retain the original strict trajectory API.
  // Build a union of nonfolding strip cells, splitting at the instantaneous
  // turning centre when the inner edge crosses it. A single self-intersecting
  // polygon would otherwise cancel portions of the corridor.
  function area(points){
    return points.reduce((a,q,i)=>{const n=points[(i+1)%points.length];return a+q.x*n.y-q.y*n.x;},0)/2;
  }
  function projectStrip(g,p,k){
    const ps=planes(k),groundParts=[],surfaceParts=[];
    const add=points=>{
      let polygon=points.map(q=>groundToCamera(q,p));
      for(const plane of ps)polygon=clipPolygon(polygon,plane);
      const pixels=polygon.map(q=>project(q,k));
      if(pixels.length<3||Math.abs(area(pixels))<1e-8)return;
      // Identical winding makes overlapping strips fill as a union.
      if(area(pixels)<0)pixels.reverse();
      surfaceParts.push(pixels);
    };
    const split=Math.abs(g.omega)>EPS&&Math.abs(g.v/g.omega)<p.corridor_width/2;
    if(split){
      const icc={x:g.v/g.omega,z:0};
      for(let i=1;i<g.center.length;i++){
        for(const edge of [g.left,g.right]){
          const part=[icc,edge[i-1],edge[i]];
          const signed=(part[1].x-icc.x)*(part[2].z-icc.z)-(part[1].z-icc.z)*(part[2].x-icc.x);
          if(Math.abs(signed)<EPS)continue;
          if(signed<0)part.reverse();
          groundParts.push(part);add(part);
        }
      }
    }else{
      const part=[...g.left,...g.right.slice().reverse()];
      groundParts.push(part);add(part);
    }
    return {groundParts,projected:{center:projectedLine(g.center,p,k),left:projectedLine(g.left,p,k),right:projectedLine(g.right,p,k),surface:[],surfaceParts}};
  }
  // Find the visible forward ground interval analytically, from the same
  // linear camera-frustum inequalities used for trajectory clipping.
  function forwardGroundInterval(p,k){
    const origin=Math.max(0,p.forward_offset);
    const a=groundToCamera({x:0,z:origin},p),b=groundToCamera({x:0,z:origin+1},p);
    let lo=0,hi=Infinity;
    for(const plane of planes(k)){
      const d=plane(a),slope=plane(b)-d;
      if(Math.abs(slope)<1e-12){if(d<0)return null;continue;}
      const edge=-d/slope;
      if(slope>0)lo=Math.max(lo,edge);else hi=Math.min(hi,edge);
    }
    if(!Number.isFinite(lo)||hi<=lo+1e-9)return null;
    return {near:origin+lo,far:origin+hi};
  }
  function referenceStrip(p,k){
    const interval=forwardGroundInterval(p,k);
    if(!interval)return null;
    const {near,far}=interval;
    // Compact stationary/pivot visual reference, not travel prediction.
    // One quarter of the configured full-speed horizon, anchored at first
    // visible ground. No fixed metre floor or pixel-size override.
    const length=.25*p.maximum_speed*p.lookahead;
    const end=Math.min(far,near+length);
    const center=[{x:0,z:near,theta:0},{x:0,z:end,theta:0}];
    const left=center.map(q=>({x:-p.corridor_width/2,z:q.z})),right=center.map(q=>({x:p.corridor_width/2,z:q.z}));
    return {center,left,right,referenceNominalSpan:length};
  }
  function calibrationGeometry(p,w,h,s,t,motor,camera={}){
    return previewGeometry(geometry(p,w,h,s,t,motor,camera),p,t);
  }
  // Actual-command projection consumes the already mapped logical outputs.
  // Do not apply motor tuning twice or use electrical direction as motion.
  function confirmedGeometry(p,w,h,t,left,right,camera={}){
    return previewGeometry(wheelGeometry(p,w,h,t,{left,right},camera),p,t);
  }
  function previewGeometry(g,p,t){
    if(!g.ok)return g;
    if(t<0||g.state==="reverse"||g.v< -1e-6){
      return {...g,state:"reverse",previewKind:"reverse",projected:{center:[],left:[],right:[],surface:[],surfaceParts:[]}};
    }
    if(g.state==="forward"||g.state==="center_only"){
      const strip=projectStrip(g,p,g.k);
      // Never replace a moving path outside the image with a resting strip.
      return {...g,...strip,previewKind:strip.projected.surfaceParts.length?"trajectory":"unavailable",
        referenceReason:strip.projected.surfaceParts.length?undefined:"Trajectory outside camera view"};
    }
    // Only stationary/pivot commands receive a nominal reference corridor.
    const reference=referenceStrip(p,g.k);
    const reason=g.state==="stationary"?"stationary":g.state==="pivot"?"pivot":"trajectory outside frame";
    if(reference){
      const strip=projectStrip({...reference,v:1,omega:0},p,g.k);
      if(strip.projected.surfaceParts.length)return {...g,...reference,...strip,previewKind:"reference",referenceReason:reason};
    }
    return {...g,previewKind:"unavailable",referenceReason:"No visible forward ground",projected:{center:[],left:[],right:[],surface:[],surfaceParts:[]}};
  }
  const toSVG=(p,k)=>[100*p.x/k.width,100*p.y/k.height].map(v=>clamp(v,0,100).toFixed(5)).join(" ");
  function paths(g){
    if(!g.ok)return {center:"",left:"",right:"",surface:""};
    const {k,projected}=g,out={};
    for(const key of ["center","left","right"])out[key]=projected[key].map(seg=>"M "+toSVG(seg[0],k)+" L "+toSVG(seg[1],k)).join(" ");
    const parts=projected.surfaceParts||[projected.surface];
    out.surface=parts.filter(part=>part.length>=3).map(part=>"M "+part.map(p=>toSVG(p,k)).join(" L ")+" Z").join(" ");
    return out;
  }
  // Calibration-only flat-ground reference lattice. Use the exact same
  // projection and frustum clipping as the physical corridor. This is not
  // inferred scene geometry, obstacle detection or a measured floor grid.
  function perspectiveGrid(p,g){
    const empty={depth:"",cross:"",horizon:"",vanishing:"",visible:false};
    if(!g?.ok||!validate(p,g.k.width,g.k.height))return empty;
    const k=g.k,spacing=.5,halfWidth=3,depth=10;
    const encode=points=>projectedLine(points,p,k).map(seg=>"M "+toSVG(seg[0],k)+" L "+toSVG(seg[1],k)).join(" ");
    const along=[],across=[];
    for(let i=-6;i<=6;i++){
      const x=i*spacing;
      along.push(encode([{x,z:p.forward_offset},{x,z:p.forward_offset+depth}]));
    }
    for(let i=1;i<=20;i++){
      const z=p.forward_offset+i*spacing;
      across.push(encode([{x:-halfWidth,z},{x:halfWidth,z}]));
    }
    // The forward direction's vanishing point is (cx,horizon). It is
    // independent of camera height, translation, steering and throttle.
    const vx=100*k.cx/k.width,vy=100*k.horizon/k.height;
    const visible=Number.isFinite(vy)&&vy>=0&&vy<=100;
    return {depth:along.filter(Boolean).join(" "),cross:across.filter(Boolean).join(" "),
      horizon:visible?"M 0 "+vy+" H 100":"",
      vanishing:visible?"M "+(vx-1.2)+" "+vy+" H "+(vx+1.2)+" M "+vx+" "+Math.max(0,vy-1.8)+" V "+Math.min(100,vy+1.8):"",
      visible};
  }
  root.PiSDPhysicalGeometry={limits,mapCommand,validate,intrinsics,groundToCamera,trajectory,geometry,calibrationGeometry,confirmedGeometry,paths,perspectiveGrid,forwardGroundInterval};
})(typeof window!=="undefined"?window:globalThis);
