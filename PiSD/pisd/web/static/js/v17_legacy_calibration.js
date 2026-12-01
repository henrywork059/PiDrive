/* Shared calibration camera lifecycle; Physical V1 owns preview geometry. */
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
  const img=$("v17CalImage"), idle=$("v17CalIdle"), live=$("v17CalLive"), close=$("v17CalFreeze");
  const steer=$("v17CalSteering"), throttle=$("v17CalThrottle");
  const cameraStatus=$("v17CalCameraStatus");
  const side=root.querySelector(".v17-calibration-side"),diagramPanel=root.querySelector(".v17-calibration-diagram"),savePanel=$("v17OverlaySaveHome");
  const previewPanel=root.querySelector(".v17-preview-panel");
  let layoutFrame=0;
  function measureWorkspace(){
    layoutFrame=0;
    if(!current.active||!side.getClientRects().length)return;
    const viewport=window.visualViewport?.height||window.innerHeight;
    const headerHeight=header?.getBoundingClientRect().height||0;
    const narrow=window.matchMedia("(max-width:1000px)").matches;
    const previewHeight=Math.ceil(previewPanel.getBoundingClientRect().height);
    // A narrow workspace shares one viewport between preview and controls.
    // Keep the preview sticky only when a useful control region can fit.
    const previewSticky=narrow&&viewport-headerHeight-previewHeight-28>=136;
    root.dataset.previewSticky=String(previewSticky);
    root.style.setProperty("--v17-preview-panel-height",previewHeight+"px");
    const available=Math.floor(viewport-headerHeight-20-(previewSticky?previewHeight+8:0));
    const fixed=diagramPanel.getBoundingClientRect().height+savePanel.getBoundingClientRect().height+12;
    // Keep a usable controls region; if insufficient, let the page scroll.
    side.dataset.bounded=String(available>=fixed+136);
    side.style.setProperty("--v17-calibration-available",Math.max(0,available)+"px");
  }
  function queueWorkspace(){if(!layoutFrame)layoutFrame=requestAnimationFrame(measureWorkspace);}
  if(typeof ResizeObserver==="function"){
    const observer=new ResizeObserver(queueWorkspace);
    for(const el of [header,previewPanel,diagramPanel,savePanel])if(el)observer.observe(el);
  }
  window.addEventListener("resize",queueWorkspace);
  window.visualViewport?.addEventListener("resize",queueWorkspace);
  let current={}, generation=0, streaming=false, starting=false, startupTimer=null;
  function previewStatus(message,tone="neutral"){cameraStatus.textContent=message;cameraStatus.dataset.tone=tone;}
  function previewButtons(){live.hidden=streaming||starting;close.hidden=!(streaming||starting);live.disabled=!!current.locked||streaming||starting;close.disabled=!(streaming||starting);}
  function stopPreview(message="Preview closed"){
    generation++;clearTimeout(startupTimer);startupTimer=null;streaming=false;starting=false;
    img.hidden=true;img.removeAttribute("src");idle.hidden=false;
    previewStatus(message,/unavailable|not opened/.test(message)?"warning":"neutral");previewButtons();redraw();
  }
  async function startPreview(){
    if(starting||streaming||current.locked||!current.active)return;
    const ticket=++generation;starting=true;previewButtons();
    previewStatus("Checking readiness…");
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
      previewStatus("Opening preview…");
      startupTimer=setTimeout(()=>{if(ticket===generation&&img.hidden)stopPreview("Camera preview unavailable; retry explicitly.");},10000);
    }catch(e){if(ticket===generation)stopPreview("Camera status unavailable; retry explicitly.");}
    finally{clearTimeout(timeout);}
  }
  img.addEventListener("load",()=>{
    if(!streaming||!img.naturalWidth||!img.naturalHeight)return;
    clearTimeout(startupTimer);startupTimer=null;img.hidden=false;idle.hidden=true;
    previewStatus("Live","good");
    redraw();
  });
  img.addEventListener("error",()=>{if(streaming)stopPreview("Camera stream unavailable; retry explicitly.");});
  live.addEventListener("click",startPreview);close.addEventListener("click",()=>stopPreview());
  document.addEventListener("visibilitychange",()=>{if(document.hidden&&(streaming||starting))stopPreview();});
  window.addEventListener("pagehide",()=>stopPreview());
  function redraw(){
    if(!current.active||!current.confirmed)return;
    window.PiSDPhysicalCalibration?.render(current);
    queueWorkspace();
  }
  // Show guide is a persisted draft field; v17_settings owns its input
  // handler and redraw. The grid and simulation inputs remain preview-only.
  for(const el of [$("v17CalGrid"),steer,throttle])el.addEventListener("input",redraw);
  $("v17CalZero").onclick=()=>{steer.value="0";throttle.value="0";redraw();};
  window.PiSDV17Calibration={update(state){
    current=state;
    if(!state.active&&(streaming||starting))stopPreview();
    previewButtons();
    redraw();
  }};
})();
