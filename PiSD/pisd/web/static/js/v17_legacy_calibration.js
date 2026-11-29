/* M05 legacy-only visual editor. No motor commands or persistence here.
   Existing V17 transaction owns all saves; the production geometry helper
   owns all point/path computation. AI remains a fixed comparison profile. */
(() => {
  "use strict";
  const $=id=>document.getElementById(id);
  const root=$("v17Calibration");
  if(!root)return;
  const header=document.querySelector(".st-topbar");
  const updateHeaderHeight=()=>document.body.style.setProperty("--v17-settings-header-height",Math.ceil(header.getBoundingClientRect().height)+"px");
  if(header){
    updateHeaderHeight();
    if(typeof ResizeObserver==="function")new ResizeObserver(updateHeaderHeight).observe(header);
    else window.addEventListener("resize",updateHeaderHeight);
  }
  const helper=window.PiSDOverlayGeometry;
  const field=key=>root.querySelector('[data-field="manual_drive.overlay.'+key+'"]');
  const keys=["turn_rate_visual_scale","path_length_scale","path_width_scale","base_y","horizon_y","perspective_scale","opacity"];
  const sliders=[...root.querySelectorAll("[data-cal-slider]")];
  const img=$("v17CalImage"), idle=$("v17CalIdle"), live=$("v17CalLive"), close=$("v17CalFreeze");
  const view=$("v17CalView"), show=$("v17CalShow"), steer=$("v17CalSteering"), throttle=$("v17CalThrottle");
  const cameraStatus=$("v17CalCameraStatus"), geometryStatus=$("v17CalGeometryStatus");
  let current={}, focused="", generation=0, streaming=false, starting=false, startupTimer=null;
  const clamp=(v,lo,hi)=>Math.min(hi,Math.max(lo,v));
  const fixedAI=Object.freeze({path_length_scale:1,curve_strength:3.35,opacity:.94,path_width_scale:.34,turn_rate_visual_scale:2.2});
  function stopPreview(message="Preview closed. Shared camera and recordings are unchanged."){
    generation++;clearTimeout(startupTimer);startupTimer=null;streaming=false;starting=false;
    img.hidden=true;img.removeAttribute("src");idle.hidden=false;
    cameraStatus.textContent=message;live.disabled=!!current.locked;close.disabled=true;
  }
  async function startPreview(){
    if(starting||streaming||current.locked||!current.active)return;
    const ticket=++generation;starting=true;live.disabled=true;close.disabled=false;
    cameraStatus.textContent="Checking neutral runtime before opening camera…";
    const controller=new AbortController(), timeout=setTimeout(()=>controller.abort(),5000);
    try{
      const r=await fetch("/api/status",{cache:"no-store",signal:controller.signal});
      const d=await r.json(),m=d.motor,a=d.ai_mode;
      if(ticket!==generation)return;
      if(!r.ok||m?.manual_lease_active!==false||a?.running!==false||a?.drive_output_enabled!==false||
         !["last_left","last_right","last_intended_left","last_intended_right"].every(k=>typeof m[k]==="number"&&Math.abs(m[k])<=1e-6)){
        stopPreview("Preview not opened: STOP and confirm neutral idle output.");return;
      }
      starting=false;streaming=true;img.src="/video_feed";
      cameraStatus.textContent="Opening one live camera stream…";
      startupTimer=setTimeout(()=>{if(ticket===generation&&img.hidden)stopPreview("Camera preview unavailable; retry explicitly.");},10000);
    }catch(e){if(ticket===generation)stopPreview("Camera status unavailable; retry explicitly.");}
    finally{clearTimeout(timeout);}
  }
  img.addEventListener("load",()=>{
    if(!streaming||!img.naturalWidth||!img.naturalHeight)return;
    clearTimeout(startupTimer);startupTimer=null;img.hidden=false;idle.hidden=true;
    cameraStatus.textContent="Live camera preview — synthetic test inputs only.";
    $("v17CalDiagram").style.aspectRatio=img.naturalWidth+" / "+img.naturalHeight;
    redraw();
  });
  img.addEventListener("error",()=>{if(streaming)stopPreview("Camera stream unavailable; retry explicitly.");});
  live.addEventListener("click",startPreview);close.addEventListener("click",()=>stopPreview());
  document.addEventListener("visibilitychange",()=>{if(document.hidden&&(streaming||starting))stopPreview();});
  window.addEventListener("pagehide",()=>stopPreview());
  function drawGroup(group,g,settings,enabled,s,t,profile){
    const width=profile==="manual"?Math.max(.05,Math.abs(settings.path_width_scale||1)):settings.path_width_scale;
    // Match existing legacy rendering semantics (including opacity fallback
    // for zero manual opacity), without changing the source renderers.
    const alpha=profile==="manual"?clamp(settings.opacity||.94,0,1):settings.opacity;
    const forward=t>=.02,reverse=g.movingReverse;
    group.style.display=enabled&&!reverse?"":"none";
    for(const p of group.querySelectorAll("[data-part]")){
      const name=p.dataset.part;p.setAttribute("d",g[name]);
      if(name==="surfacePath")p.style.opacity=String(forward?Math.max(.16,alpha*.36):Math.max(.04,alpha*.10));
      else if(name==="centerPath"){
        p.style.opacity=String(forward?Math.max(.18,alpha*.34):Math.max(.08,alpha*.16));
        p.style.strokeWidth=String((1.15+g.speed*.38)*width);p.style.strokeDasharray=forward?"none":"6 8";
      }else{
        p.style.opacity=String(forward||Math.abs(s)>=.02?alpha:Math.max(.12,alpha*.26));
        p.style.strokeWidth=String(2.25*width);
      }
      const match={turn_rate_visual_scale:"centerPath",path_length_scale:"centerPath",path_width_scale:"leftPath",perspective_scale:"surfacePath",opacity:"surfacePath"}[focused];
      p.dataset.focus=String(group.closest("svg").id==="v17CalDiagram"&&profile==="manual"&&(name===match||(focused==="path_width_scale"&&name==="rightPath")));
    }
    for(const p of group.querySelectorAll("[data-point]")){
      const point=g[p.dataset.point];p.setAttribute("cx",point.x.toFixed(2));p.setAttribute("cy",point.y.toFixed(2));
    }
  }
  function redraw(){
    if(!current.active||!current.confirmed||!helper)return;
    if(window.PiSDPhysicalCalibration?.render(current))return;
    const draft={enabled:field("enabled").checked};
    for(const key of keys){
      const el=field(key);
      if(el.value===""||!Number.isFinite(Number(el.value))){
        root.querySelectorAll("[data-cal-profile]").forEach(g=>g.style.display="none");
        $("v17CalHighlight").setAttribute("hidden","");geometryStatus.textContent="Enter finite calibration values to preview.";return;
      }
      draft[key]=Number(el.value);
    }
    const s=Number(steer.value),t=Number(throttle.value);
    $("v17CalSteeringOut").textContent=String(s);$("v17CalThrottleOut").textContent=String(t);
    const motorSettings=current.confirmed.motor;
    const manual=helper.roadGuideGeometry({steering:s,throttle:t,settings:draft,defaults:current.defaults.manual_drive.overlay,motorSettings});
    const ai=helper.roadGuideGeometry({steering:s,throttle:t,settings:fixedAI,defaults:fixedAI,motorSettings});
    if([manual,ai].some(g=>["leftPath","rightPath","centerPath","surfacePath"].some(k=>!g[k]||/NaN|Infinity/.test(g[k]))||
      [g.start.x,g.start.y,g.end.x,g.end.y].some(v=>!Number.isFinite(v)))){
      root.querySelectorAll("[data-cal-profile]").forEach(g=>g.style.display="none");
      $("v17CalHighlight").setAttribute("hidden","");geometryStatus.textContent="These finite values exceed the renderer's numerical range. Guide unavailable.";return;
    }
    for(const group of root.querySelectorAll("[data-cal-profile]")){
      const profile=group.dataset.calProfile;
      const enabled=show.checked&&(view.value==="both"||view.value===profile)&&(profile!=="manual"||draft.enabled);
      drawGroup(group,profile==="manual"?manual:ai,profile==="manual"?draft:fixedAI,enabled,s,t,profile);
    }
    const line=$("v17CalHighlight"),which=focused==="base_y"?"start":focused==="horizon_y"?"end":null;
    line.toggleAttribute("hidden",!(which&&show.checked&&view.value!=="ai"&&draft.enabled&&!manual.movingReverse));
    if(which){line.setAttribute("y1",manual[which].y);line.setAttribute("y2",manual[which].y);}
    geometryStatus.textContent=(manual.movingReverse?"Reverse: forward guide hidden. ":"")+
      "Synthetic S "+s.toFixed(2)+" / T "+t.toFixed(2)+" · "+manual.steeringMode+" · Manual draft / AI fixed.";
  }
  const descriptions={turn_rate_visual_scale:"Center path: visual turn tightness (turn-rate mode).",path_length_scale:"Center path: lookahead and projected guide length.",path_width_scale:"Left and right boundaries: corridor width.",base_y:"Projected start point: base alignment.",horizon_y:"Projected end point: horizon alignment.",perspective_scale:"Projected surface: perspective and width.",opacity:"Projected surface: legacy guide opacity."};
  for(const key of keys){
    const el=field(key);
    el.addEventListener("focus",()=>{focused=key;$("v17CalFocus").textContent=descriptions[key];redraw();});
  }
  for(const slider of sliders){
    const key=slider.dataset.calSlider.split(".").pop(),el=field(key);
    slider.addEventListener("focus",()=>{focused=key;$("v17CalFocus").textContent=descriptions[key];redraw();});
    slider.addEventListener("input",()=>{el.value=slider.value;el.dispatchEvent(new Event("input",{bubbles:true}));});
  }
  for(const el of [view,show,steer,throttle])el.addEventListener("input",redraw);
  $("v17CalZero").onclick=()=>{steer.value="0";throttle.value="0";redraw();};
  window.PiSDV17Calibration={update(state){
    current=state;
    if(!state.active&&(streaming||starting))stopPreview();
    live.disabled=state.locked||streaming||starting;
    close.disabled=!(streaming||starting);
    for(const slider of sliders){
      const el=field(slider.dataset.calSlider.split(".").pop());
      slider.disabled=state.locked;
      if(el.value!==""&&Number.isFinite(Number(el.value)))slider.value=String(clamp(Number(el.value),Number(slider.min),Number(slider.max)));
    }
    redraw();
  }};
})();
