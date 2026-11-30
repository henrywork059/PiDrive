/* V17 shared camera-first presentation. Controllers keep their original IDs
 * and bindings; only the live frame, input pad and approved controls move. */
(() => {
  "use strict";
  const mode = document.body.dataset.pisdV17;
  if (mode !== "manual" && mode !== "ai") return;
  const manual = mode === "manual";
  const byId = id => document.getElementById(id);
  const shell = byId(manual ? "manualDriveShell" : "aiModeShell");
  const panel = byId(manual ? "manualDriveCameraPanel" : "aiPreviewPanel");
  const frame = byId(manual ? "mdrvPreviewFrame" : "aiPreviewFrame");
  const stage = byId("v17CameraStage");
  const image = frame?.querySelector("img");
  const header = document.querySelector(".mdrv-topbar");
  const reason = byId(manual ? "mdrvReadyReason" : "aiReadyReason")?.closest(".pisd-readiness-reason");
  if (!shell || !panel || !frame || !image || !header || !reason || !stage) return;

  // Retain only the decoded frame in the shared presentation. Every moving
  // control below is the original node, so the existing controller remains
  // the sole owner of pointer, keyboard, capture and API events.
  stage.append(frame);
  frame.querySelector(".mdrv-drive-overlay")?.setAttribute("aria-live", "off");
  const physicalCandidate=document.body.dataset.v17PhysicalCandidate==="true";
  const physicalNotice=document.createElement("span");
  physicalNotice.className="v17-physical-candidate-status";
  physicalNotice.setAttribute("role","status");
  function physicalMessage(reason){
    const message="Experimental Physical V1 · "+reason;
    if(physicalNotice.textContent!==message)physicalNotice.textContent=message;
  }
  const emptyGeometry={surfacePath:"",leftPath:"",rightPath:"",centerPath:"",visible:false,ok:false,movingReverse:false,opacity:0,reason:"Physical V1 unavailable"};
  function project(command,status,fixed,motor){
    if(physicalCandidate)return window.PiSDV17PhysicalDriving?.project(status,image,command)||emptyGeometry;
    return window.PiSDOverlayGeometry.roadGuideGeometry({...command,settings:fixed,defaults:fixed,motorSettings:motor});
  }
  if(physicalCandidate){
    physicalMessage("Waiting for fresh camera and command");
    const prefix=manual?"mdrv":"ai";
    byId(prefix+"OverlayPathSvg")?.setAttribute("visibility","hidden");
    for(const id of ["OverlayStartPoint","OverlayEndpoint"])byId(prefix+id)?.setAttribute("visibility","hidden");
  }
  if(physicalCandidate&&manual){
    const svg=byId("mdrvOverlayPathSvg");
    const paths={surfacePath:byId("mdrvOverlaySurface"),leftPath:byId("mdrvOverlayPathWide"),rightPath:byId("mdrvOverlayPathGuide"),centerPath:byId("mdrvOverlayPath")};
    let last=null,offline=true,stopBarrier=false;
    function clear(){
      svg?.setAttribute("visibility","hidden");
      for(const p of Object.values(paths))p?.setAttribute("d","");
    }
    function render(){
      const command=last?.motor?.last_command;
      if(offline||stopBarrier||document.hidden||frame.dataset.previewMode!=="live"||
         ["stale","camera-off","idle"].includes(frame.dataset.previewState)){
        clear();
        physicalMessage(stopBarrier?"Waiting for confirmed neutral status":"Camera or command unavailable");
        return;
      }
      const g=project(command,last);
      physicalMessage(g.reason);
      if(!g.visible){clear();return;}
      for(const [key,p] of Object.entries(paths))if(p){
        p.setAttribute("d",g[key]);p.style.opacity=String(key==="surfacePath"?g.opacity*.25:g.opacity);
        p.style.strokeDasharray="none";
      }
      svg?.removeAttribute("visibility");
    }
    window.PiSDV17PhysicalManual={observe(status,lost){
      const c=status?.motor?.last_command;
      if(stopBarrier){
        if(lost||!window.PiSDV17PhysicalDriving?.valid(c)||Math.abs(c.steering)>.001||Math.abs(c.throttle)>.001){clear();return;}
        stopBarrier=false;
      }
      last=status;offline=lost;render();
    }};
    const stop=()=>{stopBarrier=true;offline=true;clear();physicalMessage("Waiting for confirmed neutral status");};
    for(const event of ["pagehide","blur","pisd:space-stop","pisd:v17-reset-input"])window.addEventListener(event,stop);
    document.addEventListener("visibilitychange",()=>{if(document.hidden)stop();});
    byId("mdrvStopTop")?.addEventListener("click",stop);
    const observer=new MutationObserver(render);
    observer.observe(frame,{attributes:true,attributeFilter:["data-preview-mode","data-preview-state"]});
    image.addEventListener("load",render);
    window.addEventListener("pagehide",()=>observer.disconnect());
    window.addEventListener("pageshow",e=>{if(e.persisted)observer.observe(frame,{attributes:true,attributeFilter:["data-preview-mode","data-preview-state"]});});
  }
  const readiness = document.createElement("div");
  readiness.className = "v17-readiness";
  readiness.setAttribute("role", "status");
  readiness.setAttribute("aria-live", "polite");
  readiness.append(reason);
  header.querySelector(".v17-ready-slot")?.append(readiness);
  // One camera-only startup per cockpit document. A warm mode switch
  // reuses the confirmed running service; a failed start never loops or arms.
  const cameraNotice = byId("v17CameraActions");
  cameraNotice.setAttribute("role", "status");
  cameraNotice.setAttribute("aria-live", "polite");
  function cameraMessage(message, state) {
    cameraNotice.textContent = message;
    cameraNotice.dataset.state = state;
    cameraNotice.hidden = !message;
  }
  let cameraStarted = false;
  window.PiSDV17CameraPreview = {
    async start(camera, requestStart, attach) {
      if (cameraStarted) return;
      cameraStarted = true;
      cameraMessage("Connecting camera…", "pending");
      try {
        if (camera?.running !== true) {
          const result = await requestStart();
          if (result?.ok !== true || result?.camera?.running !== true)
            throw new Error("Camera startup not confirmed");
        }
        // Acknowledged service is not a decoded frame. Existing readiness
        // and stream error handling still report actual camera health.
        attach();
        cameraMessage("", "attached");
      } catch (_) {
        cameraMessage("Camera unavailable. Check Camera settings and reload to retry.", "error");
      }
    }
  };
  image.addEventListener("error", () => {
    if (frame.dataset.previewMode === "live" && !document.hidden)
      cameraMessage("Camera stream unavailable. Check Camera settings and reload to retry.", "error");
  });
  image.addEventListener("load", () => {
    if (frame.dataset.previewMode === "live" && !document.hidden &&
        new URL(image.currentSrc || image.src, location.href).pathname === "/video_feed" &&
        image.naturalWidth > 0 && cameraNotice.dataset.state === "error")
      cameraMessage("", "attached");
  });
  const pad = byId(manual ? "mdrvDragPad" : "aiManualDrivePad");
  const consent = manual ? byId("mdrvArm")?.closest(".mdrv-arm") : byId("aiEnableMotor")?.closest(".ai-shared-drive-controls");
  if (consent) byId("v17AuthorityControls").append(consent);
  if (pad) {
    pad.setAttribute("aria-label", "Driving joystick. Left and right steer; up is forward throttle; down is reverse throttle. Release to stop. Arrow keys use the same controls; Space sends STOP.");
    pad.setAttribute("aria-describedby", "v17JoystickHelp");
    byId("v17JoystickDock").append(pad);
    const help=document.createElement("span");
    help.id="v17JoystickHelp";
    help.className="v17-visually-hidden";
    help.textContent="Arrow Up and Down adjust throttle. Hold Left or Right to steer; release to return to centre. Space sends STOP. Touch or drag the joystick; release to stop. Motor authority requires the explicit confirmation above.";
    byId("v17JoystickDock").append(help);
  }

  // M03: move the original controls, never clone or rebind an action.
  // Keep the camera image and its overlay as the original siblings.
  const record = byId(manual ? "mdrvRecordToggle" : "aiRecordToggle");
  const snapshot = byId(manual ? "mdrvCaptureFrame" : "aiSaveSnapshot");
  const indicator = byId(manual ? "mdrvRecordingIndicator" : "aiRecordingState");
  const captureStatus = byId(manual ? "mdrvCaptureNotice" : "aiRecordingNotice");
  // Explicit opt-in, bounded sequential visual preview. No inference
  // timer or request exists while off. Never write actuator or AI history.
  const predict = manual ? document.createElement("button") : byId("aiPredictOnce");
  if(manual){
    predict.type="button";predict.className="mdrv-button";predict.textContent="AI prediction";
    predict.dataset.v17ManualPrediction="off";predict.setAttribute("aria-pressed","false");
    const ns="http://www.w3.org/2000/svg",svg=document.createElementNS(ns,"svg");
    svg.setAttribute("viewBox","0 0 100 100");svg.setAttribute("preserveAspectRatio","none");
    svg.setAttribute("aria-hidden","true");svg.classList.add("v17-manual-prediction-guide");
    svg.setAttribute("hidden","");
    for(const part of ["leftPath","rightPath","centerPath"]){
      const p=document.createElementNS(ns,"path");p.dataset.part=part;svg.append(p);
    }
    // Same image box, but independent of the actual-command toggle.
    frame.querySelector(".mdrv-drive-overlay").after(svg);
    const notice=document.createElement("span");notice.className="v17-manual-prediction-status";
    notice.setAttribute("role","status");notice.hidden=true;
    let generation=0,nextTimer=null,requestTimer=null,expiryTimer=null,latestMotor={},latestStatus=null,online=false,controller=null;
    let active=false,epoch=null,modelId=null,lastSeq=0,interval=500,ready=false,guideVisible=true,movingReverse=false;
    function message(value){if(notice.textContent!==value)notice.textContent=value;notice.hidden=!value;}
    function clear(reason=""){
      generation++;active=false;clearTimeout(nextTimer);clearTimeout(requestTimer);clearTimeout(expiryTimer);
      controller?.abort();controller=null;lastSeq=0;
      svg.setAttribute("hidden","");predict.dataset.v17ManualPrediction="off";
      predict.setAttribute("aria-pressed","false");message(reason);
    }
    window.PiSDV17ManualPrediction={setVisible(value){
      guideVisible=Boolean(value);
      const hasPath=[...svg.querySelectorAll("path")].some(p=>Boolean(p.getAttribute("d")));
      svg.toggleAttribute("hidden",!active||!guideVisible||!hasPath||movingReverse);
    },observe(status,offline){
      const ai=status?.ai_mode||{};
      latestMotor=status?.motor||{};latestStatus=status;online=!offline;
      const newEpoch=Number.isInteger(ai.manual_visual_epoch)?ai.manual_visual_epoch:null;
      const nextModel=ai.model_id||null;
      ready=online&&status?.camera?.running===true&&ai.model_ready===true&&
        ai.running===false&&ai.drive_output_enabled===false&&!ai.camera_frame_fault_latched&&newEpoch!==null;
      const hz=Number(ai.settings?.update_hz);
      interval=Math.max(500,Number.isFinite(hz)&&hz>0?1000/hz:500);
      if(active&&(!ready||newEpoch!==epoch||nextModel!==modelId))clear("Prediction stopped; enable again explicitly.");
      epoch=newEpoch;modelId=nextModel;
    }};
    async function sample(stamp){
      if(!active||stamp!==generation)return;
      if(!ready||!online||document.hidden||frame.dataset.previewMode!=="live"){clear("Prediction unavailable; enable again explicitly.");return;}
      controller=new AbortController();
      requestTimer=setTimeout(()=>clear("Prediction timed out; enable again explicitly."),1500);
      try{
        const res=await fetch("/api/ai/predict-once",{method:"POST",headers:{"Content-Type":"application/json","X-PiSD-Manual-Visual-Prediction":"1"},body:"{}",signal:controller.signal});
        const data=await res.json();if(stamp!==generation||!active)return;
        const raw=data.raw_prediction;
        if(!res.ok||!data.ok||data.visual_only!==true||data.manual_visual_epoch!==epoch||data.model_id!==modelId||
           !Number.isInteger(data.source_frame_seq)||data.source_frame_seq<=lastSeq||
           ![raw?.steering,raw?.throttle].every(x=>typeof x==="number"&&Number.isFinite(x)&&Math.abs(x)<=1)){
          clear(data.message||"Prediction stale or unavailable; enable again explicitly.");return;
        }
        clearTimeout(requestTimer);controller=null;lastSeq=data.source_frame_seq;
        const fixed={path_length_scale:1,curve_strength:3.35,opacity:.94,path_width_scale:.34,turn_rate_visual_scale:2.2};
        const g=project(raw,latestStatus,fixed,latestMotor);
        movingReverse=g.movingReverse===true;
        for(const p of svg.querySelectorAll("path")){
          p.setAttribute("d",g[p.dataset.part]);
          if(physicalCandidate)p.style.opacity=String(g.opacity);
        }
        svg.toggleAttribute("hidden",!guideVisible||movingReverse||(physicalCandidate&&!g.visible));
        predict.dataset.v17ManualPrediction="shown";
        message(physicalCandidate?"AI prediction (raw model, not motor command): "+g.reason:
          g.movingReverse?"AI prediction: reverse guide hidden.":"AI prediction (raw model, not motor command).");
        clearTimeout(expiryTimer);expiryTimer=setTimeout(()=>clear("Prediction expired; enable again explicitly."),1500);
        // Schedule only after completion. At most 2 requests/sec, also
        // respect a lower configured AI rate. No catch-up or retry bursts.
        nextTimer=setTimeout(()=>sample(stamp),interval);
      }catch(_){if(stamp===generation)clear("Prediction unavailable; enable again explicitly.");}
    }
    predict.addEventListener("click",()=>{
      if(active){clear();return;}
      if(!ready||!online||frame.dataset.previewMode!=="live"){clear("Wait for the live camera and load an idle AI model before prediction.");return;}
      active=true;const stamp=++generation;lastSeq=0;
      predict.dataset.v17ManualPrediction="pending";predict.setAttribute("aria-pressed","true");
      message("Starting visual prediction…");void sample(stamp);
    });
    for(const event of ["pagehide","blur","pisd:space-stop","pisd:v17-reset-input"])window.addEventListener(event,()=>clear());
    document.addEventListener("visibilitychange",()=>{if(document.hidden)clear();});
    byId("mdrvStopTop")?.addEventListener("click",()=>clear());
    const observer=new MutationObserver(()=>{if(frame.dataset.previewMode!=="live")clear();});
    observer.observe(frame,{attributes:true,attributeFilter:["data-preview-mode"]});
    window.addEventListener("pagehide",()=>observer.disconnect());
    window.addEventListener("pageshow",event=>{if(event.persisted)observer.observe(frame,{attributes:true,attributeFilter:["data-preview-mode"]});});
    predict._v17Notice=notice;
  }
  if(!manual){
    const ns="http://www.w3.org/2000/svg";
    const overlay=frame.querySelector(".mdrv-drive-overlay");
    const toggle=byId("aiOverlayToggle");
    if(toggle){
      toggle.classList.add("v17-corridor-toggle","v17-command-guide-toggle");
      toggle.setAttribute("aria-label","Show or hide the confirmed-command corridor; this is not measured motion.");
      toggle.title="Show or hide the corridor from the last confirmed motor command. This is not measured motion.";
      toggle.textContent="Actual guide: "+(toggle.getAttribute("aria-pressed")==="true"?"On":"Off");
    }
    // Independent raw prediction visibility. Keep existing actual-command
    // toggle and the original overlay container available for compatibility.
    const rawToggle=document.createElement("button");
    rawToggle.type="button";rawToggle.className="mdrv-button v17-ai-guide-toggle v17-corridor-toggle v17-raw-guide-toggle";
    rawToggle.setAttribute("aria-pressed","true");
    rawToggle.title="Show or hide the fresh raw AI prediction corridor. This is not a motor command.";
    toggle?.after(rawToggle);
    const corridorControls=byId("v17CorridorControls");
    if(toggle)corridorControls.append(toggle);
    corridorControls.append(rawToggle);
    const rawGuide=document.createElementNS(ns,"svg");
    rawGuide.setAttribute("viewBox","0 0 100 100");rawGuide.setAttribute("preserveAspectRatio","none");
    rawGuide.setAttribute("aria-hidden","true");rawGuide.setAttribute("hidden","");
    rawGuide.classList.add("v17-ai-raw-guide");
    for(const part of ["leftPath","rightPath","centerPath"]){const p=document.createElementNS(ns,"path");p.dataset.part=part;rawGuide.append(p);}
    // Sibling of the original overlay: raw prediction remains independent of
    // the actual guide's existing overlay visibility toggle.
    overlay.after(rawGuide);
    const actual=byId("aiOverlayPathSvg")||overlay.querySelector("svg");
    const paths={surfacePath:byId("aiOverlaySurface"),leftPath:byId("aiOverlayPathWide"),rightPath:byId("aiOverlayPathGuide"),centerPath:byId("aiOverlayPath")};
    const fixed={path_length_scale:1,curve_strength:3.35,opacity:.94,path_width_scale:.34,turn_rate_visual_scale:2.2};
    let last=null,offline=true,showRaw=true,stopBarrier=false;
    function renderRawToggle(){
      const state=showRaw?"On":"Off";
      rawToggle.textContent="AI guide: "+state;
      rawToggle.setAttribute("aria-label","AI guide: "+state+". Raw AI prediction corridor, not a motor command.");
    }
    renderRawToggle();
    function valid(c){return [c?.steering,c?.throttle].every(x=>typeof x==="number"&&Number.isFinite(x)&&Math.abs(x)<=1);}
    const curveLabel=byId("aiOverlayCurveLabel"),modeLabel=byId("aiOverlayMode");
    function label(text,mode){if(curveLabel&&curveLabel.textContent!==text)curveLabel.textContent=text;if(modeLabel&&modeLabel.textContent!==mode)modeLabel.textContent=mode;}
    function hideRaw(){
      rawGuide.setAttribute("hidden","");
      if(physicalCandidate)for(const p of rawGuide.querySelectorAll("path"))p.setAttribute("d","");
    }
    function hideActual(){
      actual?.setAttribute("visibility","hidden");
      if(physicalCandidate)for(const p of Object.values(paths))p?.setAttribute("d","");
    }
    function hide(){
      hideRaw();hideActual();label("Command unavailable","—");
      if(physicalCandidate)physicalMessage(stopBarrier?"Waiting for confirmed neutral status; guides hidden":"Camera or command unavailable; guides hidden");
    }
    function render(){
      const ai=last?.ai_mode||last?.ai||{},command=last?.motor?.last_command,raw=ai.last_raw_prediction;
      if(offline||stopBarrier||document.hidden||frame.dataset.previewMode!=="live"){hide();return;}
      let actualReason="Command unavailable";
      frame.dataset.overlayMotion=valid(command)&&command.throttle>=.02?"forward":valid(command)&&command.throttle<-.02?"reverse":"stopped";
      label(!valid(command)?"Command unavailable":command.throttle<-.02?"Actual reverse guide hidden":command.throttle>=.02?"Confirmed command, not measured motion":"Actual command neutral",
        !valid(command)?"—":command.throttle<-.02?"REV":command.throttle>=.02?"FWD":"STOPPED");
      if(valid(command)&&command.throttle>=.02&&(physicalCandidate||window.PiSDOverlayGeometry)){
        const g=project(command,last,fixed,last.motor);
        for(const [k,p] of Object.entries(paths))if(p){p.setAttribute("d",g[k]);p.style.opacity=physicalCandidate?String(k==="surfacePath"?g.opacity*.25:g.opacity):k==="surfacePath"?".25":".94";p.style.strokeDasharray="none";}
        if(!physicalCandidate)for(const [id,point] of [["aiOverlayStartPoint",g.start],["aiOverlayEndpoint",g.end]]){const e=byId(id);if(e){e.setAttribute("cx",point.x);e.setAttribute("cy",point.y);}}
        if(physicalCandidate){
          actualReason=g.reason;
          if(g.visible)actual?.removeAttribute("visibility");else hideActual();
        }
        else actual?.removeAttribute("visibility");
      }else{
        hideActual();
        if(valid(command))actualReason=command.throttle<-.02?"Reverse guide hidden":"Command neutral; guide hidden";
      }
      const fresh=ai.running===true&&ai.model_ready===true&&Boolean(ai.last_prediction_at_utc)&&typeof ai.camera_frame_age_s==="number"&&ai.camera_frame_age_s<=ai.camera_frame_timeout_s&&!ai.camera_frame_fault_latched;
      if(!showRaw||!fresh||!valid(raw)||raw.throttle<-.02){
        hideRaw();
        if(physicalCandidate)physicalMessage("Command: "+actualReason+" · AI: "+(!showRaw?"guide off":!fresh?"no fresh prediction":!valid(raw)?"prediction unavailable":"reverse guide hidden"));
        return;
      }
      const g=project(raw,last,fixed,last.motor);
      for(const p of rawGuide.querySelectorAll("path")){
        p.setAttribute("d",g[p.dataset.part]);
        if(physicalCandidate)p.style.opacity=String(g.opacity);
      }
      if(physicalCandidate){
        physicalMessage("Command: "+actualReason+" · AI: "+g.reason);
        if(g.visible)rawGuide.removeAttribute("hidden");else hideRaw();
      }
      else rawGuide.removeAttribute("hidden");
    }
    window.PiSDV17AIDualGuide={observe(status,lost){
      const ai=status?.ai_mode||status?.ai||{},cmd=status?.motor?.last_command;
      if(stopBarrier){
        if(lost||ai.running!==false||!valid(cmd)||Math.abs(cmd.steering)>.001||Math.abs(cmd.throttle)>.001){hide();return;}
        stopBarrier=false;
      }
      last=status;offline=lost;render();
    }};
    rawToggle.addEventListener("click",()=>{showRaw=!showRaw;rawToggle.setAttribute("aria-pressed",String(showRaw));renderRawToggle();render();});
    for(const e of ["pagehide","blur","pisd:space-stop","pisd:v17-reset-input"])window.addEventListener(e,()=>{offline=true;hide();});
    document.addEventListener("visibilitychange",()=>{if(document.hidden){offline=true;hide();}});
    byId("aiStopAll")?.addEventListener("click",()=>{stopBarrier=true;offline=true;hide();});
    window.addEventListener("pisd:space-stop",()=>{stopBarrier=true;hide();});
    const observer=new MutationObserver(render);observer.observe(frame,{attributes:true,attributeFilter:["data-preview-mode"]});
    window.addEventListener("pagehide",()=>observer.disconnect());
  }
  if(manual){
    const actualToggle=byId("mdrvOverlayToggle");
    if(actualToggle){
      actualToggle.classList.add("v17-corridor-toggle","v17-command-guide-toggle");
      actualToggle.setAttribute("aria-label","Show or hide the confirmed-command corridor; this is not measured motion.");
      actualToggle.title="Show or hide the corridor from the confirmed manual command. This is not measured motion.";
      byId("v17CorridorControls").append(actualToggle);
    }
    const guideToggle=document.createElement("button");
    guideToggle.type="button";guideToggle.className="mdrv-button v17-ai-guide-toggle v17-corridor-toggle v17-raw-guide-toggle";
    guideToggle.setAttribute("aria-label","Show or hide the raw AI prediction corridor. This is not a motor command.");
    guideToggle.setAttribute("aria-pressed","true");guideToggle.textContent="AI guide";
    guideToggle.title="Show or hide the fresh raw AI prediction corridor. This is not a motor command.";
    byId("v17CorridorControls").append(guideToggle);
    guideToggle.addEventListener("click",()=>{
      const shown=guideToggle.getAttribute("aria-pressed")==="true";
      guideToggle.setAttribute("aria-pressed",String(!shown));
      stage.dataset.v17ManualGuideVisible=String(!shown);
      window.PiSDV17ManualPrediction?.setVisible(!shown);
    });
  }
  if(!manual){
    const rearm=byId("aiSafetyRearm");
    if(rearm)byId("v17AuthorityControls").append(rearm);
  }
  let placeCapture = () => {};
  let captureObserver = null;
  if (record && snapshot && indicator) {
    const dock = document.createElement("div");
    dock.className = "v17-capture-dock";
    dock.setAttribute("role","group");
    dock.setAttribute("aria-label","Capture controls");
    const buttons = document.createElement("div");
    buttons.className = "v17-capture-actions";
    buttons.append(record,snapshot);
    if (predict) {
      predict.classList.add("v17-capture-button","v17-predict-button");
      predict.setAttribute("aria-label",manual?"Toggle AI prediction":"Predict once");
      predict.title = manual?"Toggle live visual AI prediction (no motor authority)":"Predict once (does not authorize motors)";
      buttons.append(predict);
    }
    const readout = document.createElement("div");
    readout.className = "v17-capture-readout";
    readout.setAttribute("aria-label","Last confirmed motor command, not measured motion");
    const makeValue = (name) => {
      const line = document.createElement("span");
      line.append(name + " ");
      const value = document.createElement("strong");
      value.textContent = "—";
      line.append(value); readout.append(line);
      return value;
    };
    const steer = makeValue("S"), throttle = makeValue("T");
    dock.append(buttons,readout);
    if(physicalCandidate)dock.append(physicalNotice);
    if(captureStatus){
      captureStatus.classList.add("v17-capture-status");
      captureStatus.setAttribute("role","status");
      captureStatus.setAttribute("aria-live","polite");
      captureStatus.setAttribute("aria-atomic","true");
      if(record)record.setAttribute("aria-describedby",[indicator.id,captureStatus.id].filter(Boolean).join(" "));
      if(snapshot)snapshot.setAttribute("aria-describedby",captureStatus.id);
      dock.append(captureStatus);
    }
    if(manual&&predict._v17Notice)dock.append(predict._v17Notice);
    indicator.classList.add("v17-capture-indicator");
    indicator.setAttribute("role","status");
    const format = value => typeof value === "number" && Number.isFinite(value) && Math.abs(value)<=1 ?
      (value>=0?"+":"") + value.toFixed(2) : "—";
    window.PiSDV17CapturePlacement = {
      observeMotor(status, offline) {
        const command = offline ? null : status?.motor?.last_command;
        const a=format(command?.steering), b=format(command?.throttle);
        if (steer.textContent!==a) steer.textContent=a;
        if (throttle.textContent!==b) throttle.textContent=b;
      }
    };
    // Small images cannot safely fit three 44px buttons and the existing
    // guide/readouts. Use an immediately adjacent rail at those sizes.
    // Moving the same elements retains their IDs/listeners and state.
    placeCapture = () => {
      const r = frame.getBoundingClientRect();
      const placement = r.width>=700 && r.height>=340 ? "overlay" : "rail";
      if (frame.dataset.v17CapturePlacement===placement) return;
      const focused = document.activeElement;
      const keepFocus = dock.contains(focused) || indicator.contains(focused);
      frame.dataset.v17CapturePlacement = placement;
      if (placement==="overlay") frame.append(dock,indicator);
      else { frame.after(dock); dock.append(indicator); }
      if (keepFocus && focused?.isConnected) focused.focus({preventScroll:true});
    };
    placeCapture();
    captureObserver = new ResizeObserver(placeCapture);
    captureObserver.observe(frame);
  }
  const nav = byId("v17ModeNav");
  // Settings sits beside the two-mode selector, not inside it.
  const settingsLink = document.createElement("a");
  settingsLink.className = "pisd-front-link v17-settings-link";
  settingsLink.href = "/settings?layout=v17&return=" + mode;
  settingsLink.textContent = "Settings";
  header.querySelector(".mdrv-actions").prepend(settingsLink);
  const arm = byId(manual ? "mdrvArm" : "aiEnableMotor");
  const feedback = document.createElement("span");
  feedback.setAttribute("role", "status");
  feedback.setAttribute("aria-live", "polite");
  feedback.hidden = true;
  feedback.style.flexBasis = "100%";
  nav.append(feedback);
  const transition = window.PiSDV17TransitionFactory.create({
    fetchImpl: (...args) => window.fetch(...args),
    fenced: true,
    onAuthorityLost: message => {
      if (arm) { arm.checked = false; arm.disabled = false; }
      window.dispatchEvent(new Event("pisd:v17-reset-input"));
      feedback.hidden = false; feedback.textContent = message;
    },
    disarm: () => {
      if (arm) { arm.checked = false; arm.disabled = true; }
      window.dispatchEvent(new Event("pisd:v17-reset-input"));
      document.body.dataset.pisdV17Transition = "locked";
    },
    status: (state, message) => {
      document.body.dataset.pisdV17Transition = state;
      nav.setAttribute("aria-busy", String(state === "pending"));
      feedback.hidden = false;
      feedback.textContent = message;
    },
    navigate: url => window.location.assign(url),
  });
  window.PiSDV17Transition = transition;
  const guardedNavigationMessage = "Use a normal click to let PiSD confirm STOP before switching pages.";
  const isUnmodifiedPrimaryClick = event => event.type === "click" && event.button === 0 &&
    !event.metaKey && !event.ctrlKey && !event.shiftKey && !event.altKey;
  function blockAlternativeNavigation(event) {
    if (isUnmodifiedPrimaryClick(event)) return false;
    event.preventDefault();
    feedback.hidden = false;
    feedback.textContent = guardedNavigationMessage;
    return true;
  }
  let armReplay = false;
  arm?.addEventListener("change", async event => {
    if (armReplay) return;
    if (!arm.checked) { transition.abandon(); return; }
    event.stopImmediatePropagation();
    arm.checked = false; arm.disabled = true;
    window.dispatchEvent(new Event("pisd:v17-reset-input"));
    const granted = await transition.claim();
    if (document.body.dataset.pisdV17Transition === "locked" || document.body.dataset.pisdV17Transition === "pending") return;
    arm.disabled = false; arm.checked = granted;
    feedback.hidden = false;
    feedback.textContent = granted ? "Backend authority confirmed; fresh operator input required." : "Authority refused; STOP or check readiness before retrying.";
    if (granted) {
      armReplay = true;
      try { arm.dispatchEvent(new Event("change",{bubbles:true})); } finally { armReplay = false; }
    }
  }, true);
  window.addEventListener("pisd:space-stop", () => {
    transition.clearAuthority();
    if (arm) arm.checked = false;
    window.dispatchEvent(new Event("pisd:v17-reset-input"));
    feedback.hidden = false; feedback.textContent = "STOP requested; confirm backend status.";
  });
  window.addEventListener("pagehide", () => transition.abandon());
  document.addEventListener("visibilitychange", () => { if (document.hidden) transition.abandon(); });
  window.addEventListener("blur", () => transition.abandon());
  for (const link of [...nav.querySelectorAll("a"), ...header.querySelectorAll("a.pisd-front-link")]) {
    for (const type of ["auxclick", "contextmenu", "dragstart"]) {
      link.addEventListener(type, blockAlternativeNavigation);
    }
    link.addEventListener("click", event => {
      if (blockAlternativeNavigation(event)) return;
      event.preventDefault();
      if (link.getAttribute("aria-current") === "page") return;
      void transition.switchTo(link.href);
    });
  }

  // The existing cockpit aspect observer continues to own decoded ratio.
  // Only the header measurement is new, so large text and narrow widths
  // do not push a nominally full-height camera underneath the sticky STOP.
  const measure = () => {
    document.body.style.setProperty("--v17-header-height", `${Math.ceil(header.getBoundingClientRect().height)}px`);
  };
  measure();
  const observer = new ResizeObserver(measure);
  observer.observe(header);
  window.addEventListener("pagehide", () => { observer.disconnect(); captureObserver?.disconnect(); });
  // BFCache restoration must reattach the presentation observer, not a
  // controller or a stream. Existing controllers own lifecycle/STOP.
  window.addEventListener("pageshow", event => {
    if (event.persisted) {
      observer.observe(header);
      captureObserver?.observe(frame);
      measure(); placeCapture();
    }
  });
  document.body.dataset.pisdV17Ready = "true";
})();
