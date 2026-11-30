/* Physical V1 is the sole settings preview. The driving renderer remains unchanged. */
(()=>{
  "use strict";
  const $=id=>document.getElementById(id),root=$("v17Calibration");
  if(!root)return;
  const G=window.PiSDPhysicalGeometry,guide=$("v17PhysicalGuide"),diagram=$("v17PhysicalDiagram"),tabs=$("v17PhysicalTabs");
  const grid=$("v17PerspectiveGrid"),gridToggle=$("v17CalGrid");
  const field=k=>root.querySelector('[data-field="manual_drive.physical_overlay.'+k+'"]');
  const keys=Object.keys(G.limits),ns="http://www.w3.org/2000/svg";
  let last=null,tab="side",focused="camera_height";
  const help={camera_height:"Camera height above flat ground (metres)",pitch:"Downward camera pitch (degrees)",horizontal_fov:"Effective horizontal field of view (degrees)",forward_offset:"Camera forward offset from axle (metres)",optical_y:"Optical centre as fraction of image height",wheel_track:"Distance between wheel centres (metres)",corridor_width:"Constant projected corridor width (metres)",turn_correction:"Experimental angular-rate scale",maximum_speed:"Estimated speed at unit logical wheel command (metres per second)",lookahead:"Prediction duration (seconds); at rest, reference length is estimated maximum speed × lookahead",opacity:"Guide opacity (fraction)"};
  function element(tag,attrs,text){
    const e=document.createElementNS(ns,tag);for(const [k,v] of Object.entries(attrs))e.setAttribute(k,String(v));if(text)e.textContent=text;diagram.append(e);return e;
  }
  const line=(a,b,highlight=false)=>element("line",{x1:a[0],y1:a[1],x2:b[0],y2:b[1],"data-highlight":highlight});
  const label=(x,y,t)=>element("text",{x,y},t);
  const path=(points,role,highlight=false,closed=false)=>element("path",{d:points.length?"M "+points.map(p=>p.join(" ")).join(" L ")+(closed?" Z":""):"","data-role":role,"data-highlight":highlight});
  // Side and top are local technical views. Equal world-axis scales retain
  // physical proportions; padding accommodates fixed-size schematic markers.
  function fitPoints(points){
    const xs=points.map(q=>q[0]),ys=points.map(q=>q[1]);
    const minX=Math.min(...xs),maxX=Math.max(...xs),minY=Math.min(...ys),maxY=Math.max(...ys);
    const scale=Math.min(282/Math.max(.001,maxX-minX),112/Math.max(.001,maxY-minY));
    const cx=(minX+maxX)/2,cy=(minY+maxY)/2;
    return q=>[160+(q[0]-cx)*scale,72+(q[1]-cy)*scale];
  }
  function drawDiagram(g,p,enabled){
    diagram.replaceChildren();
    const metrics=$("v17DiagramMetrics");
    metrics.replaceChildren();
    const metric=(name,value)=>{
      const item=document.createElement("span");
      item.className="v17-diagram-metric";
      const term=document.createElement("span");term.textContent=name;
      const val=document.createElement("strong");val.textContent=value;
      item.append(term,val);metrics.append(item);
    };
    const image=tab==="image"&&g.ok;
    const ratio=image?g.k.width/g.k.height:320/144;
    diagram.setAttribute("viewBox",image?"0 0 100 100":"0 0 320 144");
    diagram.setAttribute("preserveAspectRatio",image?"none":"xMidYMid meet");
    diagram.style.aspectRatio=String(ratio);
    diagram.style.setProperty("--v17-diagram-ratio",String(ratio));
    diagram.dataset.diagramView=tab;
    if(!g.ok){label(16,72,"Calibration unavailable");return;}
    const segment=(a,b,role,highlight=false)=>{
      const e=line(a,b,highlight);e.setAttribute("data-role",role);return e;
    };
    const marker=(q,role,r=3)=>element("circle",{cx:q[0],cy:q[1],r,"data-role":role});
    if(image){
      if(gridToggle.checked){
        const lattice=G.perspectiveGrid(p,g);
        for(const key of ["depth","cross","horizon","vanishing"])element("path",{d:lattice[key],class:"v17-perspective-diagram-line","data-grid":key});
      }
      const y=100*g.k.horizon/g.k.height,cy=p.optical_y*100;
      if(!gridToggle.checked&&y>=0&&y<=100)element("path",{d:"M 0 "+y+" H 100",class:"v17-perspective-diagram-line","data-grid":"horizon"});
      segment([0,cy],[100,cy],"optical_reference",focused==="optical_y");
      segment([48,cy],[52,cy],"optical_reference",true);
      segment([50,Math.max(0,cy-2)],[50,Math.min(100,cy+2)],"optical_reference",true);
      if(enabled&&p.opacity>0)for(const [k,d] of Object.entries(G.paths(g)))element("path",{d,"data-role":k==="surface"?"corridor":k,"data-highlight":k==="center",opacity:p.opacity});
      metric("Optical centre",cy.toFixed(1)+"%");
      metric("Horizon",y.toFixed(1)+"%"+(y<0||y>100?" · off frame":""));
    }else if(tab==="side"){
      // Local mount/FOV illustration, intentionally independent of lookahead.
      // Ray lengths are illustrative; the angles and mount coordinates are real draft values.
      const axle=[0,0],base=[p.forward_offset,0],cam=[p.forward_offset,-p.camera_height];
      const a=p.pitch*Math.PI/180,top=g.k.topAngle*Math.PI/180,bottom=g.k.bottomAngle*Math.PI/180;
      const length=Math.max(.18,p.camera_height*1.65,Math.abs(p.forward_offset)*.55);
      const ray=ang=>[cam[0]+length*Math.cos(ang),cam[1]+length*Math.sin(ang)];
      // Common camera-depth plane, not equal Euclidean ray lengths.
      const plane=delta=>[cam[0]+length*(Math.cos(a)-Math.tan(delta)*Math.sin(a)),cam[1]+length*(Math.sin(a)+Math.tan(delta)*Math.cos(a))];
      const upper=plane(-top),axis=plane(0),lower=plane(bottom);
      const ground=G.forwardGroundInterval(p,g.k);
      const localHit=ground&&ground.near>=p.forward_offset&&ground.near<=p.forward_offset+length*2?[ground.near,0]:null;
      const points=[axle,base,cam,upper,axis,lower,ray(0),...(localHit?[localHit]:[])];
      const extent=Math.max(.08,Math.max(...points.map(q=>q[0]))-Math.min(...points.map(q=>q[0])));
      const groundA=[Math.min(...points.map(q=>q[0]))-extent*.08,0],groundB=[Math.max(...points.map(q=>q[0]))+extent*.08,0];
      const xy=fitPoints([...points,groundA,groundB]),c=xy(cam),b=xy(base),ax=xy(axle);
      const angular=["pitch","horizontal_fov","optical_y"].includes(focused);
      path([c,xy(upper),xy(lower)],"fov",angular,true);
      segment(xy(groundA),xy(groundB),"ground");
      segment(ax,b,"offset",focused==="forward_offset");
      segment(b,c,"mount",focused==="camera_height");
      segment(c,xy(upper),"fov_edge",angular);
      segment(c,xy(lower),"fov_edge",angular);
      segment(c,xy(axis),"optical_axis",focused==="pitch");
      segment(c,xy(ray(0)),"reference");
      if(localHit){segment(c,xy(localHit),"ground_ray");marker(xy(localHit),"ground_hit",3);}
      marker(ax,"axle",4);
      marker(b,"base",2.5);
      element("rect",{x:c[0]-8,y:c[1]-5,width:16,height:10,rx:2,transform:"rotate("+p.pitch+" "+c.join(" ")+")","data-role":"camera"});
      marker(c,"camera_origin",2.5);
      metric("Height",p.camera_height.toFixed(2)+" m");
      metric("Pitch",p.pitch.toFixed(1)+"°");
      metric("Vertical FOV",g.k.verticalFov.toFixed(1)+"°");
      metric("Offset",p.forward_offset.toFixed(2)+" m");
      metric("First visible ground",ground?ground.near.toFixed(3)+" m from axle":"None");
      metric("Far visible ground",ground?(Number.isFinite(ground.far)?ground.far.toFixed(3)+" m":"Unbounded"):"None");
    }else{
      const cam=[0,-p.forward_offset],origin=[0,0],leftWheel=[-p.wheel_track/2,0],rightWheel=[p.wheel_track/2,0];
      const visible=g.previewKind==="trajectory"||g.previewKind==="reference"||g.referenceReason==="Trajectory outside camera view",full=visible;
      const world=q=>[q.x,-q.z];
      const center=visible?g.center.map(world):[],left=full?g.left.map(world):[],right=full?g.right.map(world):[];
      const extent=Math.max(.1,p.wheel_track,p.corridor_width,Math.abs(p.forward_offset),...center.map(q=>Math.hypot(...q)));
      const angle=p.horizontal_fov*Math.PI/360,rayLength=extent*.7;
      const rays=[-1,1].map(sign=>[sign*rayLength*Math.sin(angle),cam[1]-rayLength*Math.cos(angle)]);
      const xy=fitPoints([origin,cam,leftWheel,rightWheel,...rays,...center,...left,...right]);
      const c=xy(cam),ax=xy(origin),l=xy(leftWheel),r=xy(rightWheel);
      path([c,...rays.map(xy)],"fov",focused==="horizontal_fov",true);
      for(const end of rays)segment(c,xy(end),"fov_edge",focused==="horizontal_fov");
      if(full){
        const parts=g.groundParts||[[...g.left,...g.right.slice().reverse()]];
        const d=parts.map(part=>"M "+part.map(q=>xy(world(q)).join(" ")).join(" L ")+" Z").join(" ");
        element("path",{d,"data-role":"corridor","data-highlight":focused==="corridor_width"});
        path(left.map(xy),"boundary",focused==="corridor_width");
        path(right.map(xy),"boundary",focused==="corridor_width");
      }
      if(visible)path(center.map(xy),"center",["turn_correction","maximum_speed","lookahead"].includes(focused));
      segment(l,r,"track",focused==="wheel_track");
      segment(ax,c,"offset",focused==="forward_offset");
      for(const q of [l,r])element("rect",{x:q[0]-3,y:q[1]-7,width:6,height:14,rx:2,"data-role":"wheel"});
      marker(ax,"axle",3.5);marker(c,"camera_origin",3.5);
      metric("Wheel track",p.wheel_track.toFixed(2)+" m");
      metric("Camera FOV (optical)",p.horizontal_fov.toFixed(1)+"°");
      metric("Path",g.previewKind==="reference"?"Reference · "+g.referenceReason:g.previewKind==="unavailable"?g.referenceReason:g.previewKind==="reverse"?"Reverse":g.truncated?"Forward · 90° limit":"Forward");
    }
    const length=g.previewKind==="reference"?g.center.at(-1).z-g.center[0].z:Math.abs(g.v)*g.duration;
    metric("Corridor width",p.corridor_width.toFixed(3)+" m");
    metric(g.previewKind==="reference"?"Reference span":"Estimated travel",length.toFixed(3)+" m");
  }
  function selectTab(next){tab=next;for(const e of tabs.querySelectorAll("button"))e.setAttribute("aria-pressed",String(e.dataset.physicalTab===tab));$("v17CalDiagramTitle").textContent=tab[0].toUpperCase()+tab.slice(1)+" geometry";if(last)render(last);}
  for(const b of tabs.querySelectorAll("button"))b.onclick=()=>selectTab(b.dataset.physicalTab);
  for(const key of keys){
    const el=field(key),slider=root.querySelector('[data-physical-slider="'+el.dataset.field+'"]');
    el.title=help[key];el.setAttribute("aria-description",help[key]);slider.title=help[key];slider.setAttribute("aria-description",help[key]);
    const focus=()=>{focused=key;$("v17CalFocus").textContent="";root.querySelectorAll(".v17-parameter-row").forEach(row=>row.dataset.focused=String(row.contains(el)));selectTab(["camera_height","pitch","forward_offset"].includes(key)?"side":key==="optical_y"||key==="opacity"?"image":"top");};
    el.addEventListener("focus",focus);slider.addEventListener("focus",focus);
    slider.addEventListener("input",()=>{el.value=slider.value;el.dispatchEvent(new Event("input",{bubbles:true}));});
  }
  function render(state){
    last=state;
    const notice=$("v17PhysicalProjectionNotice");
    notice.hidden=false;
    for(const el of root.querySelectorAll('[data-cal-engine="physical_v1"]'))el.hidden=false;
    diagram.removeAttribute("hidden");tabs.hidden=false;
    const p={schema_version:state.confirmed.manual_drive.physical_overlay.schema_version};
    for(const key of keys){const el=field(key);p[key]=el.value===""?NaN:Number(el.value);
      const slider=root.querySelector('[data-physical-slider="'+el.dataset.field+'"]');slider.disabled=state.locked;if(Number.isFinite(p[key]))slider.value=String(p[key]);
      const invalid=!Number.isFinite(p[key])||p[key]<G.limits[key][0]||p[key]>G.limits[key][1];
      el.setAttribute("aria-invalid",String(invalid));el.closest(".v17-parameter-row").dataset.invalid=String(invalid);
    }
    const img=$("v17CalImage"),decoded=!img.hidden&&img.naturalWidth>0&&img.naturalHeight>0;
    const w=decoded?img.naturalWidth:state.confirmed.camera.width,h=decoded?img.naturalHeight:state.confirmed.camera.height;
    // The idle drawing must use the same coordinate rectangle as the grid.
    if(Number.isFinite(w)&&Number.isFinite(h)&&w>0&&h>0)$("v17CalIdle").style.aspectRatio=w+" / "+h;
    const s=Number($("v17CalSteering").value),t=Number($("v17CalThrottle").value);
    $("v17CalSteeringOut").textContent=s.toFixed(2);$("v17CalThrottleOut").textContent=t.toFixed(2);
    const g=G.calibrationGeometry(p,w,h,s,t,state.confirmed.motor,state.confirmed.camera);
    const paths=G.paths(g);
    const lattice=gridToggle.checked&&g.ok?G.perspectiveGrid(p,g):null;
    grid.toggleAttribute("hidden",!lattice);
    for(const el of grid.querySelectorAll("[data-grid]")){
      const d=lattice?.[el.dataset.grid]||"";
      if(el.getAttribute("d")!==d)el.setAttribute("d",d);
    }
    const gridLegend=$("v17GridLegend");
    gridLegend.hidden=!g.ok||!gridToggle.checked;
    gridLegend.querySelector('[data-swatch="horizon"]').parentElement.hidden=!lattice?.visible;
    gridToggle.title=!g.ok?"Perspective grid unavailable: "+g.reason:lattice&&!lattice.visible?"Calculated vanishing point outside the image. Visible ground grid is clipped to the frame.":"Projected flat-ground reference grid; 0.5 metre spacing. Amber cross marks the calculated forward vanishing point.";
    for(const el of guide.querySelectorAll("path")){el.setAttribute("d",paths[el.dataset.physical]);el.style.opacity=String(el.dataset.physical==="surface"?p.opacity*.18:p.opacity);}
    const enabled=$("v17CalShow").checked;
    const corridorVisible=g.ok&&enabled&&p.opacity>0&&Boolean(paths.center||paths.left||paths.right||paths.surface);
    guide.toggleAttribute("hidden",!corridorVisible);
    $("v17CorridorLegend").hidden=!corridorVisible;
    const message=!g.ok?g.reason:!enabled||p.opacity===0?"Guide hidden":
      g.previewKind==="reverse"?"Reverse · guide hidden":
      g.previewKind==="reference"?"Reference corridor · "+g.referenceReason+" · "+(g.center.at(-1).z-g.center[0].z).toFixed(3)+" m visible span (nominal "+(p.maximum_speed*p.lookahead).toFixed(3)+" m)":
      g.previewKind==="unavailable"?(g.referenceReason||"No visible forward ground")+" · check camera angle / lookahead":
      g.truncated?"Path limited to 90°":"";
    if(notice.textContent!==message)notice.textContent=message;
    notice.hidden=!message;
    notice.dataset.tone=!g.ok?"error":g.previewKind==="unavailable"||g.previewKind==="reference"||g.truncated?"warning":"neutral";
    $("v17CalDiagramTitle").textContent=tab[0].toUpperCase()+tab.slice(1)+" geometry";
    drawDiagram(g,p,enabled);
    $("v17CalGeometryStatus").textContent=g.ok?(decoded?"Live ":"Configured ")+w+" × "+h:"";
    $("v17CalGeometryStatus").hidden=!g.ok;
    $("v17CalGeometryStatus").title="Estimated logical wheel speeds, not measured.";
    return true;
  }
  window.PiSDPhysicalCalibration={render};
})();
