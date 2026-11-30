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
  const help={camera_height:"Camera height above flat ground (metres)",pitch:"Downward camera pitch (degrees)",horizontal_fov:"Effective horizontal field of view (degrees)",forward_offset:"Camera forward offset from axle (metres)",optical_y:"Optical centre as fraction of image height",wheel_track:"Distance between wheel centres (metres)",corridor_width:"Constant projected corridor width (metres)",turn_correction:"Experimental angular-rate scale",maximum_speed:"Estimated speed at unit logical wheel command (metres per second)",lookahead:"Prediction duration (seconds)",opacity:"Guide opacity (fraction)"};
  function element(tag,attrs,text){
    const e=document.createElementNS(ns,tag);for(const [k,v] of Object.entries(attrs))e.setAttribute(k,String(v));if(text)e.textContent=text;diagram.append(e);return e;
  }
  const line=(a,b,highlight=false)=>element("line",{x1:a[0],y1:a[1],x2:b[0],y2:b[1],"data-highlight":highlight});
  const label=(x,y,t)=>element("text",{x,y},t);
  const path=(points,role,highlight=false,closed=false)=>element("path",{d:points.length?"M "+points.map(p=>p.join(" ")).join(" L ")+(closed?" Z":""):"","data-role":role,"data-highlight":highlight});
  function drawDiagram(g,p){
    diagram.replaceChildren();
    if(!g.ok){label(3,12,"Unsupported preview");return;}
    diagram.setAttribute("preserveAspectRatio",tab==="image"?"none":"xMidYMid meet");
    diagram.style.aspectRatio=tab==="image"?g.k.width+" / "+g.k.height:"16 / 9";
    if(tab==="image"){
      if(gridToggle.checked){
        const lattice=G.perspectiveGrid(p,g);
        for(const key of ["depth","cross","horizon","vanishing"])element("path",{d:lattice[key],class:"v17-perspective-diagram-line","data-grid":key});
      }
      const y=100*g.k.horizon/g.k.height,cy=p.optical_y*100;
      line([0,cy],[100,cy],focused==="optical_y");line([50,cy-3],[50,cy+3],true);
      if(!gridToggle.checked&&y>=0&&y<=100)line([0,y],[100,y],focused==="pitch"||focused==="horizontal_fov");
      label(3,8,"Optical centre "+cy.toFixed(1)+"%");
      label(3,15,"Horizon "+y.toFixed(1)+"%");
      for(const [k,d] of Object.entries(G.paths(g)))element("path",{d,"data-role":k==="surface"?"corridor":k,"data-highlight":k==="center"});
    }else if(tab==="side"){
      const range=Math.max(.5,p.camera_height,Math.abs(p.forward_offset),p.maximum_speed*p.lookahead);
      const scale=34/range,ax=34,ground=78,x=ax+p.forward_offset*scale,y=ground-p.camera_height*scale;
      line([4,ground],[96,ground]);line([ax,ground],[x,ground],focused==="forward_offset");
      line([x,ground],[x,y],focused==="camera_height");
      element("circle",{cx:x,cy:y,r:1.6,fill:"#57ffed"});
      const a=p.pitch*Math.PI/180,top=g.k.topAngle*Math.PI/180,bottom=g.k.bottomAngle*Math.PI/180;
      for(const [role,ang] of [["upper_ray",a-top],["optical_axis",a],["lower_ray",a+bottom]]){
        const ray=line([x,y],[x+28*Math.cos(ang),y+28*Math.sin(ang)],["pitch","horizontal_fov","optical_y"].includes(focused));
        ray.setAttribute("data-role",role);
      }
      label(3,8,"Mount height "+p.camera_height.toFixed(2)+" m");
      label(3,15,"Vertical FOV "+g.k.verticalFov.toFixed(1)+"°");
      label(3,22,"Pitch "+p.pitch.toFixed(1)+"°");
    }else{
      const extent=Math.max(.2,p.wheel_track,p.corridor_width,Math.abs(p.forward_offset),...g.center.map(q=>Math.max(Math.abs(q.x),Math.abs(q.z))));
      const scale=35/extent,xy=q=>[50+q.x*scale,53-q.z*scale];
      line(xy({x:-p.wheel_track/2,z:0}),xy({x:p.wheel_track/2,z:0}),focused==="wheel_track");
      const cam={x:0,z:p.forward_offset},c=xy(cam),angle=p.horizontal_fov*Math.PI/360;
      for(const sign of [-1,1])line(c,xy({x:sign*extent*Math.sin(angle),z:cam.z+extent*Math.cos(angle)}),focused==="horizontal_fov");
      if(g.state==="forward")path([...g.left,...g.right.slice().reverse()].map(xy),"corridor",focused==="corridor_width",true);
      if(g.state==="forward"||g.state==="center_only")path(g.center.map(xy),"center",["turn_correction","maximum_speed","lookahead"].includes(focused));
      label(3,8,"Track "+p.wheel_track.toFixed(2)+" m");
      label(3,15,"Corridor "+p.corridor_width.toFixed(2)+" m");
      label(3,94,"Estimated path — "+g.state.replace("_"," ")+(g.truncated?" (limited arc)":""));
    }
  }
  function selectTab(next){tab=next;for(const e of tabs.querySelectorAll("button"))e.setAttribute("aria-pressed",String(e.dataset.physicalTab===tab));$("v17CalDiagramTitle").textContent=tab[0].toUpperCase()+tab.slice(1)+" geometry";if(last)render(last);}
  for(const b of tabs.querySelectorAll("button"))b.onclick=()=>selectTab(b.dataset.physicalTab);
  for(const key of keys){
    const el=field(key),slider=root.querySelector('[data-physical-slider="'+el.dataset.field+'"]');
    el.title=help[key];el.setAttribute("aria-description",help[key]);slider.title=help[key];
    const focus=()=>{focused=key;$("v17CalFocus").textContent=help[key];root.querySelectorAll(".v17-parameter-row").forEach(row=>row.dataset.focused=String(row.contains(el)));selectTab(["camera_height","pitch","forward_offset"].includes(key)?"side":key==="optical_y"||key==="opacity"?"image":"top");};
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
      const slider=root.querySelector('[data-physical-slider="'+el.dataset.field+'"]');slider.disabled=state.locked;if(Number.isFinite(p[key]))slider.value=String(p[key]);}
    const img=$("v17CalImage"),w=img.naturalWidth||state.confirmed.camera.width,h=img.naturalHeight||state.confirmed.camera.height;
    const s=Number($("v17CalSteering").value),t=Number($("v17CalThrottle").value);
    $("v17CalSteeringOut").textContent=s.toFixed(2);$("v17CalThrottleOut").textContent=t.toFixed(2);
    const g=G.geometry(p,w,h,s,t,state.confirmed.motor,state.confirmed.camera);
    const paths=G.paths(g);
    const lattice=gridToggle.checked&&g.ok?G.perspectiveGrid(p,g):null;
    grid.toggleAttribute("hidden",!lattice);
    for(const el of grid.querySelectorAll("[data-grid]")){
      const d=lattice?.[el.dataset.grid]||"";
      if(el.getAttribute("d")!==d)el.setAttribute("d",d);
    }
    gridToggle.title=!g.ok?"Perspective grid unavailable: "+g.reason:lattice&&!lattice.visible?"Calculated vanishing point outside the image. Visible ground grid is clipped to the frame.":"Projected flat-ground reference grid; 0.5 metre spacing. Amber cross marks the calculated forward vanishing point.";
    for(const el of guide.querySelectorAll("path")){el.setAttribute("d",paths[el.dataset.physical]);el.style.opacity=String(el.dataset.physical==="surface"?p.opacity*.18:p.opacity);}
    const enabled=$("v17CalShow").checked&&root.querySelector('[data-field="manual_drive.overlay.enabled"]').checked;
    guide.toggleAttribute("hidden",!g.ok||!enabled);
    const message=!g.ok?g.reason:!enabled||p.opacity===0?"Physical guide hidden by preview controls.":
      ["reverse","stationary","pivot"].includes(g.state)?"Forward guide hidden: "+g.state+".":
      !paths.center?(paths.left||paths.right||paths.surface?"Centreline outside image; clipped corridor fragment only.":"Projected guide outside visible image."):
      g.state==="center_only"?"Centreline only: corridor unsupported for this turn.":"Projected corridor visible; illustrative geometry only.";
    if(notice.textContent!==message)notice.textContent=message;
    notice.dataset.tone=!g.ok?"error":g.truncated||g.state==="center_only"?"warning":"neutral";
    $("v17CalDiagramTitle").textContent=tab[0].toUpperCase()+tab.slice(1)+" geometry";
    drawDiagram(g,p);
    $("v17CalGeometryStatus").textContent=g.ok?(img.naturalWidth?"Live frame ":"Configured frame ")+w+" × "+h+(g.truncated?" · 90° preview limit":""):"";
    $("v17CalGeometryStatus").title="Estimated logical wheel speeds, not measured.";
    return true;
  }
  window.PiSDPhysicalCalibration={render};
})();
