/* M06 opt-in settings preview only. The existing driving renderer remains legacy. */
(()=>{
  "use strict";
  const $=id=>document.getElementById(id),root=$("v17Calibration");
  if(!root)return;
  const G=window.PiSDPhysicalGeometry,engine=$("v17CalEngine"),guide=$("v17PhysicalGuide"),diagram=$("v17PhysicalDiagram"),tabs=$("v17PhysicalTabs");
  const field=k=>root.querySelector('[data-field="manual_drive.physical_overlay.'+k+'"]');
  const keys=Object.keys(G.limits),ns="http://www.w3.org/2000/svg";
  let last=null,tab="side",focused="camera_height",wasPhysical=false;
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
      const y=100*g.k.horizon/g.k.height,cy=p.optical_y*100;
      line([0,cy],[100,cy],focused==="optical_y");line([50,cy-3],[50,cy+3],true);
      if(y>=0&&y<=100)line([0,y],[100,y],focused==="pitch"||focused==="horizontal_fov");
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
    const focus=()=>{focused=key;$("v17CalFocus").textContent=help[key];selectTab(["camera_height","pitch","forward_offset"].includes(key)?"side":key==="optical_y"||key==="opacity"?"image":"top");};
    el.addEventListener("focus",focus);slider.addEventListener("focus",focus);
    slider.addEventListener("input",()=>{el.value=slider.value;el.dispatchEvent(new Event("input",{bubbles:true}));});
  }
  function render(state){
    last=state;
    const active=engine.value===JSON.stringify("physical_v1");
    const note=$("v17CalNote"),notice=$("v17PhysicalProjectionNotice");
    note.textContent=active?"Experimental physical preview only. Illustrative camera and wheel-speed calibration; never commands motors. Driving pages retain legacy geometry.":"Visual-only legacy guide. Manual values are editable; AI uses its existing fixed profile. Synthetic test inputs never command the vehicle.";
    notice.hidden=!active;
    for(const el of root.querySelectorAll("[data-cal-engine]"))el.hidden=el.dataset.calEngine!==(active?"physical_v1":"legacy");
    guide.toggleAttribute("hidden",!active);diagram.toggleAttribute("hidden",!active);tabs.hidden=!active;
    $("v17CalDiagram").toggleAttribute("hidden",active);
    $("v17CalView").closest("label").hidden=active;
    root.querySelector(".v17-calibration-legend").hidden=active;
    if(!active){if(wasPhysical){$("v17CalDiagramTitle").textContent="Image geometry";$("v17CalFocus").textContent="Focus a calibration control to inspect its image-space effect.";}wasPhysical=false;return false;}
    wasPhysical=true;
    root.querySelectorAll("[data-cal-profile]").forEach(e=>e.style.display="none");
    $("v17CalHighlight").setAttribute("hidden","");
    const p={schema_version:state.confirmed.manual_drive.physical_overlay.schema_version};
    for(const key of keys){const el=field(key);p[key]=el.value===""?NaN:Number(el.value);
      const slider=root.querySelector('[data-physical-slider="'+el.dataset.field+'"]');slider.disabled=state.locked;if(Number.isFinite(p[key]))slider.value=String(p[key]);}
    const img=$("v17CalImage"),w=img.naturalWidth||state.confirmed.camera.width,h=img.naturalHeight||state.confirmed.camera.height;
    const s=Number($("v17CalSteering").value),t=Number($("v17CalThrottle").value);
    $("v17CalSteeringOut").textContent=String(s);$("v17CalThrottleOut").textContent=String(t);
    const g=G.geometry(p,w,h,s,t,state.confirmed.motor,state.confirmed.camera);
    const paths=G.paths(g);
    for(const el of guide.querySelectorAll("path")){el.setAttribute("d",paths[el.dataset.physical]);el.style.opacity=String(el.dataset.physical==="surface"?p.opacity*.18:p.opacity);}
    const enabled=$("v17CalShow").checked&&root.querySelector('[data-field="manual_drive.overlay.enabled"]').checked;
    guide.toggleAttribute("hidden",!g.ok||!enabled);
    const message=!g.ok?g.reason:!enabled||p.opacity===0?"Physical guide hidden by preview controls.":
      ["reverse","stationary","pivot"].includes(g.state)?"Forward guide hidden: "+g.state+".":
      !paths.center?(paths.left||paths.right||paths.surface?"Centreline outside image; clipped corridor fragment only.":"Projected guide outside visible image."):
      g.state==="center_only"?"Centreline only: corridor unsupported for this turn.":"Projected corridor visible; illustrative geometry only.";
    if(notice.textContent!==message)notice.textContent=message;
    $("v17CalDiagramTitle").textContent=tab[0].toUpperCase()+tab.slice(1)+" geometry";
    drawDiagram(g,p);
    $("v17CalGeometryStatus").textContent=g.ok?"Experimental V1 — "+g.state.replace("_"," ")+(g.truncated?"; preview limited to first 90°":"")+"; estimated logical wheel speeds, not measured. "+(img.naturalWidth?"Decoded frame ":"Configured image ")+w+" × "+h+".":g.reason;
    return true;
  }
  window.PiSDPhysicalCalibration={render};
})();
