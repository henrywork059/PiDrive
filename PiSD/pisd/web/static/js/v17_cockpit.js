/* V17 shared camera-first presentation. Controllers keep their original IDs
 * and bindings; only the live frame, input pad and approved controls move. */
(() => {
  "use strict";
  const mode = document.body.dataset.pisdV17;
  if (mode !== "manual" && mode !== "ai") return;
  const manual = mode === "manual";
  const unified = document.body.dataset.v17Unified === "true";
  const physicalCandidate=document.body.dataset.v17PhysicalCandidate==="true";
  const hardwarePreview=physicalCandidate&&document.body.dataset.v17PhysicalHardwarePreview==="true";
  const usesPhysical=status=>physicalCandidate||unified&&status?.runtime_mode==="emulator";
  const physicalCalibrationUnavailable=status=>unified&&status?.runtime_mode==="hardware"&&!hardwarePreview;
  const legacyOverlayDefaults={path_length_scale:1,curve_strength:3.35,opacity:.94,path_width_scale:.34,turn_rate_visual_scale:2.2};
  const legacyCalibration=status=>({...legacyOverlayDefaults,...(status?.settings?.manual_drive?.overlay||{})});
  function freshPhysicalCamera(status){
    const age=Date.now()-Date.parse(status?.camera?.last_frame_at||"");
    return status?.camera?.running===true&&Number.isFinite(age)&&age>=-1000&&age<=2500;
  }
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
    cameraNotice.classList.toggle("v17-visually-hidden", unified && state === "pending");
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
  // Retain controller state internally; do not render the legacy confirmation card.
  if (consent) consent.hidden = true;
  if (!manual && !unified) {
    const previewAction = byId("aiStartPreview");
    if (previewAction) {
      previewAction.textContent = "Preview AI";
      previewAction.title = "Run AI prediction without motor output.";
      previewAction.setAttribute("aria-label", "Start AI preview without motor output");
      byId("v17AuthorityControls").append(previewAction);
    }
  }
  if (pad) {
    pad.setAttribute("aria-label", "Driving joystick. Left and right steer; up is forward throttle; down is reverse throttle. Release to stop. Arrow keys use the same controls; Space sends STOP.");
    pad.setAttribute("aria-describedby", "v17JoystickHelp");
    byId("v17JoystickDock").append(pad);
    const help=document.createElement("span");
    help.id="v17JoystickHelp";
    help.className="v17-visually-hidden";
    help.textContent="Arrow Up and Down adjust throttle. Hold Left or Right to steer; release to return to centre. Space sends STOP. Touch or drag the joystick; release to stop. First deliberate input requests driving authority; after acknowledgement, release and use fresh input. On hardware, the first deliberate input explicitly enables motors; release and use fresh input. No motion on entry.";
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
  const predict = (manual||unified) ? document.createElement("button") : null;
  if(predict){
    predict.type="button";predict.className="mdrv-button";predict.textContent="AI prediction";
    predict.dataset.v17ManualPrediction="off";predict.setAttribute("aria-pressed","false");
    const ns="http://www.w3.org/2000/svg",svg=document.createElementNS(ns,"svg");
    // Reviewed B2/F1/P4/N2 icon: visual feedback only, no controller or API.
    if(unified){
      const make=(tag,attrs,parent)=>{
        const element=document.createElementNS(ns,tag);
        for(const [key,value] of Object.entries(attrs))element.setAttribute(key,String(value));
        parent.append(element);return element;
      };
      const icon=make("svg",{viewBox:"0 0 100 100","aria-hidden":"true",focusable:"false",class:"v17-prediction-icon",fill:"none",stroke:"currentColor","stroke-width":3.5,"stroke-linecap":"round","stroke-linejoin":"round"},predict);
      const brain="M48 13C35 3 24 13 24 27C12 29 9 43 17 50C9 63 20 77 30 76C34 87 45 85 48 76V13M24 27Q37 26 37 39M17 50Q29 41 37 49M30 76Q27 63 38 60";
      const branches=["M48 26H60V17H69","M48 43H66L78 35H83","M48 58H83","M48 73H60V83H69"];
      const nodes=[[73,17],[87,35],[87,58],[73,83]];
      make("path",{d:brain},icon);
      for(const d of branches)make("path",{d},icon);
      for(const [cx,cy] of nodes)make("circle",{cx,cy,r:4,fill:"currentColor",class:"v17-prediction-terminal"},icon);
      const trace=make("g",{class:"v17-prediction-trace"},icon);
      make("path",{d:"M48 50V13C35 3 24 13 24 27C12 29 9 43 17 50C9 63 20 77 30 76C34 87 45 85 48 76V50","pathLength":1},trace);
      make("path",{d:"M24 27Q37 26 37 39M17 50Q29 41 37 49M30 76Q27 63 38 60","pathLength":1},trace);
      for(const d of branches)make("path",{d,pathLength:1},trace);
      const signal=make("g",{class:"v17-prediction-signal"},icon);
      branches.forEach((d,i)=>make("path",{d,pathLength:1,style:"animation-delay:"+(-i*.5)+"s"},signal));
      // Keep the pending signal and activation trace separate. Confirmed
      // continuous light follows the existing brain folds as well as branches.
      const continuous=make("g",{class:"v17-prediction-continuous"},icon);
      // Exact approved trace treatment: diffuse stroke plus pale core.
      [brain,...branches].forEach((d,i)=>{
        for(const [cls,width] of [["soft",7.8],["core",3.38]])
          make("path",{d,pathLength:1,"stroke-width":width,class:"v17-trace-"+cls,style:"--v17-trace-delay:"+(-i*.35)+"s"},continuous);
      });
      const halos=make("g",{class:"v17-prediction-halos"},icon);
      nodes.forEach(([cx,cy],i)=>make("ellipse",{cx,cy,rx:10.4,ry:10.4,stroke:"none",class:"v17-node-halo",style:"--v17-trace-delay:"+(-(i+1)*.35)+"s"},halos));
      for(const cls of ["v17-prediction-active-core","v17-secondary-light-face"]){
        const layer=document.createElement("span");layer.className=cls;
        layer.setAttribute("aria-hidden","true");predict.append(layer);
      }
      predict.setAttribute("aria-busy","false");
    }
    svg.setAttribute("viewBox","0 0 100 100");svg.setAttribute("preserveAspectRatio","none");
    svg.setAttribute("aria-hidden","true");svg.classList.add("v17-manual-prediction-guide");
    svg.setAttribute("hidden","");
    for(const part of ["surfacePath","leftPath","rightPath","centerPath"]){
      const p=document.createElementNS(ns,"path");p.dataset.part=part;svg.append(p);
    }
    // Same image box, but independent of the actual-command toggle.
    frame.querySelector(".mdrv-drive-overlay").after(svg);
    const visualLighting=unified?window.PiSDV17CorridorLighting?.attach(svg,{
      surface:svg.querySelector('[data-part="surfacePath"]'),left:svg.querySelector('[data-part="leftPath"]'),right:svg.querySelector('[data-part="rightPath"]'),center:svg.querySelector('[data-part="centerPath"]')
    },"visual"):null;
    const notice=document.createElement("span");notice.className="v17-manual-prediction-status"+(unified?" v17-visually-hidden":"");
    notice.id="v17ManualPredictionNotice";
    notice.setAttribute("role","status");notice.setAttribute("aria-live","polite");notice.hidden=true;
    predict.setAttribute("aria-describedby",notice.id);
    let generation=0,nextTimer=null,requestTimer=null,expiryTimer=null,latestMotor={},latestStatus=null,online=false,controller=null;
    let active=false,epoch=null,modelId=null,lastSeq=0,interval=500,ready=false,guideVisible=true,movingReverse=false;
    // Explicit display intent survives ordinary controller transitions, not faults.
    let wanted=false,driveSource=false,stopPending=false,restorePending=false;
    const returnKey="pisd.v17.visual-prediction.return";
    let restoreModel=null;
    // Transfer only a display preference through intentional Settings return.
    // No driving state, actuator credentials or authority are restored.
    if(unified){
      try{
        const marker=JSON.parse(sessionStorage.getItem(returnKey)||"null");
        sessionStorage.removeItem(returnKey);
        restorePending=marker?.phase==="return"&&typeof marker.modelId==="string"&&marker.modelId.length>0;
        restoreModel=restorePending?marker.modelId:null;
      }catch(_){}
      if(restorePending){wanted=true;predict.setAttribute("aria-pressed","true");}
    }
    const transitionBusy=()=>document.body.dataset.v17AIOutputOpen==="true"||document.body.dataset.v17AIActivationPending==="true"||["locked","pending","failed"].includes(document.body.dataset.pisdV17Transition);
    function refusalReason(){
      const ai=latestStatus?.ai_mode||latestStatus?.ai||{};
      if(!online)return "Prediction unavailable: connection not confirmed.";
      if(ai.model_ready!==true||!modelId)return "Prediction unavailable: no AI model deployed.";
      return "Wait for the live camera and an idle AI model before prediction.";
    }
    function message(value){
      if(notice.textContent!==value)notice.textContent=value;
      notice.hidden=!value;
      notice.dataset.tone=/unavailable|expired|timed out|stopped|Wait for|stale/i.test(value)?"warning":"neutral";
      predict.title=value||"Toggle live visual AI prediction (no motor authority)";
    }
    let refusalTimer=null;
    function cancelRefusal(){clearTimeout(refusalTimer);refusalTimer=null;predict.classList.remove("v17-refused-glow");}
    function rejectPrediction(reason){
      clear(reason);if(document.hidden)return;
      void predict.offsetWidth;
      predict.classList.add("v17-refused-glow");refusalTimer=setTimeout(cancelRefusal,unified?2000:1100);
    }
    function clear(reason="",explicit=false,preserve=false){
      if(!preserve){wanted=false;restorePending=false;restoreModel=null;}
      driveSource=false;
      const wasShown=predict.dataset.v17ManualPrediction==="shown";
      cancelRefusal();
      if(unified){
        predict.dataset.v17PredictionMotion=explicit&&wasShown?"deactivate":"idle";
        predict.setAttribute("aria-busy","false");
      }
      generation++;active=false;clearTimeout(nextTimer);clearTimeout(requestTimer);clearTimeout(expiryTimer);
      controller?.abort();controller=null;lastSeq=0;
      svg.setAttribute("hidden","");visualLighting?.hide();
      for(const p of svg.querySelectorAll("path"))p.setAttribute("d","");predict.dataset.v17ManualPrediction="off";
      predict.setAttribute("aria-pressed",String(unified&&wanted));message(reason);
    }
    function confirmPrediction(){
      // Only the first validated response starts motion. Later samples never
      // restart it; every clear/fault/STOP fences both inference and visuals.
      if(unified&&predict.dataset.v17ManualPrediction!=="shown"){
        predict.dataset.v17PredictionMotion="activate";
        predict.setAttribute("aria-busy","false");
      }
      predict.dataset.v17ManualPrediction="shown";
    }
    function suspend(reason=""){clear(reason,false,unified&&wanted);}
    function beginStop(){
      if(!unified){clear();return;}
      stopPending=true;suspend("Waiting for STOP confirmation.");
    }
    function completeStop(status,confirmed){
      if(!unified||!stopPending)return;
      stopPending=false;
      const ai=status?.ai_mode||status?.ai,physical=status?.hardware_requested===true;
      if(!confirmed||!window.PiSDV17TransitionFactory.neutralAck({...status,ai})||
         status?.safety?.latched!==false||status?.unified_ai_fault||
         status?.motor?.actuator_fault_latched===true||status?.motor?.neutral_unconfirmed===true||
         (physical&&!window.PiSDV17TransitionFactory.physicalMotorVerified(status.motor))){
        clear("STOP or neutral output unconfirmed; prediction disabled.");return;
      }
      // Only a subsequent valid observation can start visual-only sampling.
    }
    function renderPrediction(raw,status){
      if(physicalCalibrationUnavailable(status)){
        rejectPrediction("Physical V1 requires explicit experimental hardware preview; legacy guide not substituted.");return false;
      }
        const physical=usesPhysical(status);
        if(physical){
          if(!freshPhysicalCamera(status)){rejectPrediction("Prediction unavailable: camera frame stale or unconfirmed.");return false;}
          const g=window.PiSDV17LivePhysical.project(status,image.naturalWidth,image.naturalHeight,raw,false,hardwarePreview);
          if(!g.ok){rejectPrediction(g.reason||"Prediction unavailable.");return false;}
          // A genuine off-frame prediction is not a failed inference.
          movingReverse=g.previewKind==="reverse";
          for(const p of svg.querySelectorAll("path")){
            p.setAttribute("d",g.paths[p.dataset.part.replace("Path","")]);
            p.style.opacity=String(g.opacity);
          }
          svg.toggleAttribute("hidden",!guideVisible||movingReverse||g.opacity===0);
          visualLighting?.update({color:"amber",visible:!svg.hasAttribute("hidden"),forward:g.state==="forward"&&g.previewKind!=="reference",opacity:g.opacity,surfaceAlpha:g.opacity*.18});
          confirmPrediction();
          message(g.previewKind==="unavailable"?"AI prediction: trajectory outside camera view.":movingReverse?"AI prediction: reverse guide hidden.":g.previewKind==="reference"?"AI prediction reference, not motor command.":"AI prediction (raw model, not motor command).");
        }else{
          const fixed=legacyOverlayDefaults,calibration=legacyCalibration(status);
          const opacity=Math.max(0,Math.min(1,Number(calibration.opacity)));
          const g=window.PiSDOverlayGeometry.roadGuideGeometry({...raw,settings:calibration,defaults:fixed,motorSettings:status?.motor||{}});
          movingReverse=g.movingReverse===true;
          for(const p of svg.querySelectorAll("path")){p.setAttribute("d",g[p.dataset.part]);p.style.opacity=String(opacity);}
          svg.toggleAttribute("hidden",!guideVisible||movingReverse||opacity===0);
          visualLighting?.update({color:"amber",visible:!svg.hasAttribute("hidden"),forward:raw.throttle>=.02&&freshPhysicalCamera(status),opacity,surfaceAlpha:opacity*.18});
          confirmPrediction();
          message(g.movingReverse?"AI prediction: reverse guide hidden.":"AI prediction (raw model, not motor command).");
        }
      return true;
    }
    window.PiSDV17ManualPrediction={stop:()=>suspend(),beginStop,completeStop,
      cancelStop(){if(stopPending){stopPending=false;clear("Prediction paused; enable again explicitly.");}},
      cancelTransition(){stopPending=false;clear("Prediction transition interrupted; enable again explicitly.");},
      rememberSettingsReturn(){
        try{
          if(unified&&wanted&&!stopPending&&online&&modelId)
            sessionStorage.setItem(returnKey,JSON.stringify({phase:"settings",modelId}));
          else sessionStorage.removeItem(returnKey);
        }catch(_){}
      },
      isActive:()=>active||driveSource,hasPending:()=>Boolean(controller),setVisible(value){
      guideVisible=Boolean(value);
      const hasPath=[...svg.querySelectorAll("path")].some(p=>Boolean(p.getAttribute("d")));
      svg.toggleAttribute("hidden",!(active||driveSource)||!guideVisible||!hasPath||movingReverse);
      if(svg.hasAttribute("hidden"))visualLighting?.hide();
    },observe(status,offline){
      const ai=status?.ai_mode||status?.ai||{};
      const previousAI=latestStatus?.ai_mode||latestStatus?.ai||{};
      // Explicit STOP also clears the published timestamp and can retain an
      // earlier error message. Only a non-transition worker failure is an
      // inference fault here; hard backend fault latches remain independent.
      const pausing=stopPending||transitionBusy();
      const workerFailed=!pausing&&(driveSource||previousAI.running===true)&&
        Number(ai.loop_consecutive_failures)>0&&Boolean(ai.last_error)&&!ai.last_prediction_at_utc;
      latestMotor=status?.motor||{};latestStatus=status;online=!offline;
      const newEpoch=Number.isInteger(ai.manual_visual_epoch)?ai.manual_visual_epoch:null;
      const nextModel=ai.model_id||null;
      ready=online&&status?.camera?.running===true&&ai.model_ready===true&&
        ai.running===false&&ai.drive_output_enabled===false&&!ai.camera_frame_fault_latched&&newEpoch!==null&&typeof nextModel==="string"&&nextModel.length>0;
      const hz=Number(ai.settings?.update_hz);
      interval=Math.max(500,Number.isFinite(hz)&&hz>0?1000/hz:500);
      const changed=newEpoch!==epoch||nextModel!==modelId;
      const modelChanged=(modelId!==null&&nextModel!==modelId)||(restorePending&&nextModel!==restoreModel);
      if(!unified&&active&&(!ready||changed))rejectPrediction("Prediction stopped; enable again explicitly.");
      if(unified&&wanted){
        let unavailable="";
        if(!online||document.hidden)unavailable="connection or focus not confirmed";
        else if(status?.safety?.latched===true||status?.unified_ai_fault||
                status?.motor?.actuator_fault_latched===true||ai.camera_frame_fault_latched===true)unavailable="safety fault";
        else if(document.body.dataset.pisdV17Transition==="failed")unavailable="STOP unconfirmed";
        else if(!pausing&&status?.motor?.neutral_unconfirmed===true)unavailable="neutral output unconfirmed";
        else if(restorePending&&(ai.running!==false||ai.drive_output_enabled!==false||
                status?.motor?.manual_lease_active!==false||
                !["last_intended_left","last_intended_right","last_left","last_right"].every(k=>
                  typeof status?.motor?.[k]==="number"&&Number.isFinite(status.motor[k])&&Math.abs(status.motor[k])<=1e-6)))unavailable="Settings return not confirmed idle";
        else if(workerFailed)unavailable="worker inference failed";
        else if(modelChanged||ai.model_ready!==true)unavailable="model changed or unavailable";
        else if((status?.camera?.running!==true&&!restorePending)||cameraNotice.dataset.state==="error")unavailable="camera unavailable";
        if(unavailable){
          rejectPrediction("Prediction unavailable: "+unavailable+"; enable again after recovery.");
        }else if(pausing){
          if(active||driveSource)suspend("Prediction paused for safe transition.");
        }else if(ai.running===true){
          if(active)suspend();
          const raw=ai.last_raw_prediction;
          const fresh=Boolean(ai.last_prediction_at_utc)&&Number.isFinite(ai.camera_frame_age_s)&&
             Number.isFinite(ai.camera_frame_timeout_s)&&ai.camera_frame_age_s<=ai.camera_frame_timeout_s&&
             [raw?.steering,raw?.throttle].every(x=>typeof x==="number"&&Number.isFinite(x)&&Math.abs(x)<=1);
          if(fresh&&frame.dataset.previewMode==="live"){
            restorePending=false;driveSource=true;renderPrediction(raw,status);
          }else if(driveSource)suspend("Waiting for fresh AI prediction.");
        }else{
          if((active&&changed)||driveSource)suspend();
          if(!active&&ready&&ai.visual_prediction_active!==true&&frame.dataset.previewMode==="live"){
            epoch=newEpoch;modelId=nextModel;restorePending=false;startVisual();
          }
        }
      }
      if(unified)predict.disabled=document.body.dataset.v17AIOutputOpen==="true"||document.body.dataset.v17AIActivationPending==="true";
      epoch=newEpoch;modelId=nextModel;
      predict.dataset.v17VisualEpoch=online&&newEpoch!==null?String(newEpoch):"unknown";
    }};
    async function sample(stamp){
      if(!active||stamp!==generation)return;
      if(!ready||!online||document.hidden||frame.dataset.previewMode!=="live"||cameraNotice.dataset.state==="error"){rejectPrediction("Prediction unavailable; enable again explicitly.");return;}
      controller=new AbortController();
      requestTimer=setTimeout(()=>rejectPrediction("Prediction timed out; enable again explicitly."),1500);
      try{
        const res=await fetch("/api/ai/predict-once",{method:"POST",headers:{"Content-Type":"application/json","X-PiSD-Manual-Visual-Prediction":"1"},body:"{}",signal:controller.signal});
        const data=await res.json();if(stamp!==generation||!active)return;
        const raw=data.raw_prediction;
        if(unified&&((res.ok&&data.ok&&data.visual_only===true&&data.manual_visual_epoch!==epoch)||
           data.message==="AI state changed; prediction discarded.")){
          suspend("Waiting for current AI state.");return;
        }
        if(res.ok&&data.ok&&data.visual_only===true&&data.manual_visual_epoch!==epoch){
          rejectPrediction("Prediction stale: AI state changed; enable again after status readback.");return;
        }
        if(!res.ok||!data.ok||data.visual_only!==true||data.model_id!==modelId||
           !Number.isInteger(data.source_frame_seq)||data.source_frame_seq<=lastSeq||
           ![raw?.steering,raw?.throttle].every(x=>typeof x==="number"&&Number.isFinite(x)&&Math.abs(x)<=1)){
          rejectPrediction(data.message||"Prediction stale or unavailable; enable again explicitly.");return;
        }
        clearTimeout(requestTimer);controller=null;lastSeq=data.source_frame_seq;
        if(!renderPrediction(raw,latestStatus))return;
        clearTimeout(expiryTimer);expiryTimer=setTimeout(()=>rejectPrediction("Prediction expired; enable again explicitly."),1500);
        // Schedule only after completion. At most 2 requests/sec, also
        // respect a lower configured AI rate. No catch-up or retry bursts.
        nextTimer=setTimeout(()=>sample(stamp),interval);
      }catch(_){if(stamp===generation)rejectPrediction("Prediction unavailable; enable again explicitly.");}
    }
    function startVisual(){
      if(!ready||!online||frame.dataset.previewMode!=="live"||cameraNotice.dataset.state==="error"||document.hidden||document.body.dataset.v17AIOutputOpen==="true"||document.body.dataset.v17AIActivationPending==="true"||(unified&&(stopPending||transitionBusy()))){rejectPrediction(refusalReason());return;}
      if(physicalCalibrationUnavailable(latestStatus)){rejectPrediction("Physical V1 requires explicit experimental hardware preview; legacy guide not substituted.");return;}
      cancelRefusal();wanted=true;driveSource=false;active=true;const stamp=++generation;lastSeq=0;
      predict.dataset.v17ManualPrediction="pending";predict.setAttribute("aria-pressed","true");
      if(unified){predict.dataset.v17PredictionMotion="pending";predict.setAttribute("aria-busy","true");}
      message("Starting visual prediction…");void sample(stamp);
    }
    predict.addEventListener("click",event=>{
      if(event.isTrusted!==true)return;
      if(active||wanted||driveSource){clear("",true);return;}
      if(unified){
        const observed=latestStatus?.ai_mode||latestStatus?.ai||{};
        if(observed.running===true&&online&&!transitionBusy()&&!stopPending){
          wanted=true;predict.setAttribute("aria-pressed","true");message("Waiting for fresh AI prediction.");
          window.PiSDV17ManualPrediction.observe(latestStatus,false);return;
        }
      }
      if(!stopPending)startVisual();
    });
    for(const event of ["pagehide","blur"])window.addEventListener(event,()=>clear());
    window.addEventListener("pisd:space-stop",beginStop);
    window.addEventListener("pisd:v17-reset-input",()=>{if(!unified)clear();});
    document.addEventListener("visibilitychange",()=>{if(document.hidden)clear();});
    byId(manual?"mdrvStopTop":"aiStopAll")?.addEventListener("click",beginStop);
    image.addEventListener("error",()=>{if(active)rejectPrediction("Camera preview unavailable; enable prediction again after recovery.");else clear();});
    const observer=new MutationObserver(()=>{if(frame.dataset.previewMode!=="live"&&!restorePending)clear();});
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
    if(!unified)corridorControls.append(rawToggle);
    else {
      rawToggle.remove();
      predict.classList.add("v17-corridor-toggle","v17-raw-guide-toggle","v17-predict-button");
      predict.setAttribute("aria-label","AI prediction only — no motor control");
      corridorControls.append(predict);
      corridorControls.append(predict._v17Notice);
    }
    const rawGuide=document.createElementNS(ns,"svg");
    rawGuide.setAttribute("viewBox","0 0 100 100");rawGuide.setAttribute("preserveAspectRatio","none");
    rawGuide.setAttribute("aria-hidden","true");rawGuide.setAttribute("hidden","");
    rawGuide.classList.add("v17-ai-raw-guide");
    for(const part of ["surfacePath","leftPath","rightPath","centerPath"]){const p=document.createElementNS(ns,"path");p.dataset.part=part;rawGuide.append(p);}
    // Sibling of the original overlay: raw prediction remains independent of
    // the actual guide's existing overlay visibility toggle.
    overlay.after(rawGuide);
    const actual=byId("aiOverlayPathSvg")||overlay.querySelector("svg");
    // Physical coordinates fill the decoded image, unlike the old inset road SVG.
    const physicalGuide=document.createElementNS(ns,"svg");
    physicalGuide.setAttribute("viewBox","0 0 100 100");physicalGuide.setAttribute("preserveAspectRatio","none");
    physicalGuide.setAttribute("aria-hidden","true");physicalGuide.setAttribute("hidden","");
    physicalGuide.classList.add("v17-live-physical-guide");
    for(const key of ["surface","left","right","center"]){const p=document.createElementNS(ns,"path");p.dataset.physical=key;physicalGuide.append(p);}
    overlay.after(physicalGuide);
    const physicalLighting=unified?window.PiSDV17CorridorLighting?.attach(physicalGuide,{
      surface:physicalGuide.querySelector('[data-physical="surface"]'),left:physicalGuide.querySelector('[data-physical="left"]'),right:physicalGuide.querySelector('[data-physical="right"]'),center:physicalGuide.querySelector('[data-physical="center"]')
    },"physical"):null;
    const rawLighting=unified?window.PiSDV17CorridorLighting?.attach(rawGuide,{
      surface:rawGuide.querySelector('[data-part="surfacePath"]'),left:rawGuide.querySelector('[data-part="leftPath"]'),right:rawGuide.querySelector('[data-part="rightPath"]'),center:rawGuide.querySelector('[data-part="centerPath"]')
    },"raw"):null;
    const physicalNotice=document.createElement("span");
    physicalNotice.className="v17-live-physical-note";physicalNotice.setAttribute("role","status");physicalNotice.hidden=true;
    corridorControls.append(physicalNotice);
    function physicalMessage(text,tone="neutral"){
      if(physicalNotice.textContent!==text)physicalNotice.textContent=text;
      physicalNotice.dataset.tone=tone;physicalNotice.hidden=!text;
      // Normal reference/limit annotations stay accessible but no longer
      // occupy the camera view. Actual projection failures remain visible.
      physicalNotice.classList.toggle("v17-visually-hidden",tone==="neutral");
    }
    function hidePhysical(){physicalGuide.setAttribute("hidden","");physicalLighting?.hide();for(const p of physicalGuide.querySelectorAll("path"))p.setAttribute("d","");}
    let physicalKey=null,physicalResult=null;
    function renderPhysical(command){
      actual?.setAttribute("visibility","hidden");legacyLighting?.hide();frame.dataset.v17GuideVisible="false";
      const engine=window.PiSDV17LivePhysical,w=image.naturalWidth,h=image.naturalHeight;
      const key=engine.key(last,w,h,command,true,hardwarePreview);
      if(key!==physicalKey){physicalResult=engine.project(last,w,h,command,true,hardwarePreview);physicalKey=key;}
      const g=physicalResult;
      if(!g.ok){hidePhysical();frame.dataset.overlayMotion="unknown";label("Command unavailable","—");physicalMessage(g.reason,"warning");return;}
      const motion=g.state==="reverse"?"reverse":g.state==="stationary"?"stopped":g.state==="pivot"?"pivot":"forward";
      frame.dataset.overlayMotion=motion;
      label(motion==="reverse"?"Actual reverse guide hidden":motion==="forward"?"Confirmed command, not measured motion":motion==="pivot"?"Pivot reference, not measured motion":"Stationary reference, not measured motion",motion==="reverse"?"REV":motion==="forward"?"FWD":motion==="pivot"?"PIVOT":"STOPPED");
      const visible=toggle?.getAttribute("aria-pressed")==="true"&&g.opacity>0&&Boolean(g.paths.surface);
      for(const p of physicalGuide.querySelectorAll("path")){
        const d=g.paths[p.dataset.physical],alpha=String(p.dataset.physical==="surface"?g.opacity*.18:g.opacity);
        if(p.getAttribute("d")!==d)p.setAttribute("d",d);
        if(p.style.opacity!==alpha)p.style.opacity=alpha;
      }
      physicalGuide.toggleAttribute("hidden",!visible);
      physicalLighting?.update({color:window.PiSDV17CorridorLighting.actualTone(last,command),visible,forward:motion==="forward"&&g.previewKind!=="reference",opacity:g.opacity,surfaceAlpha:g.opacity*.18});
      physicalMessage(g.previewKind==="unavailable"?(g.referenceReason||"No visible forward ground"):g.previewKind==="reference"&&visible?"Reference corridor: "+g.referenceReason:g.truncated&&visible?"90° path limit":"",g.previewKind==="unavailable"?"warning":"neutral");
    }
    toggle?.addEventListener("click",()=>queueMicrotask(render));
    const paths={surfacePath:byId("aiOverlaySurface"),leftPath:byId("aiOverlayPathWide"),rightPath:byId("aiOverlayPathGuide"),centerPath:byId("aiOverlayPath")};
    const legacyLighting=unified?window.PiSDV17CorridorLighting?.attach(actual,{surface:paths.surfacePath,left:paths.leftPath,right:paths.rightPath,center:paths.centerPath},"legacy"):null;
    const fixed=legacyOverlayDefaults;
    let last=null,offline=true,showRaw=!unified,stopBarrier=false,previewFailed=false;
    function confirmedNeutral(status){
      const motor=status?.motor,ai=status?.ai_mode||status?.ai;
      return motor?.manual_lease_active===false&&ai?.drive_output_enabled===false&&
        ["last_left","last_right","last_intended_left","last_intended_right"].every(k=>
          typeof motor[k]==="number"&&Number.isFinite(motor[k])&&Math.abs(motor[k])<=1e-6);
    }
    function guideCommand(status){
      const command=status?.motor?.last_command;
      if(valid(command))return command;
      // No command on a fresh runtime is not proof of motion. Only a
      // positively observed neutral state permits a stationary reference.
      return unified&&confirmedNeutral(status)?{steering:0,throttle:0}:null;
    }
    function renderRawToggle(){
      const state=showRaw?"On":"Off";
      (rawToggle.querySelector("[data-v17-guide-label]")||rawToggle).textContent="AI guide: "+state;
      rawToggle.setAttribute("aria-label","AI guide: "+state+". Raw AI prediction corridor, not a motor command.");
    }
    renderRawToggle();
    function valid(c){return [c?.steering,c?.throttle].every(x=>typeof x==="number"&&Number.isFinite(x)&&Math.abs(x)<=1);}
    const curveLabel=byId("aiOverlayCurveLabel"),modeLabel=byId("aiOverlayMode");
    function label(text,mode){if(curveLabel&&curveLabel.textContent!==text)curveLabel.textContent=text;if(modeLabel&&modeLabel.textContent!==mode)modeLabel.textContent=mode;}
    function hide(){rawGuide.setAttribute("hidden","");rawLighting?.hide();legacyLighting?.hide();for(const p of rawGuide.querySelectorAll("path"))p.setAttribute("d","");hidePhysical();physicalMessage("");actual?.setAttribute("visibility","hidden");frame.dataset.v17GuideVisible="false";label("Command unavailable","—");}
    function render(){
      const ai=last?.ai_mode||last?.ai||{},command=guideCommand(last),raw=ai.last_raw_prediction;
      if(offline||stopBarrier||previewFailed||document.hidden||frame.dataset.previewMode!=="live"||last?.camera?.running!==true){hide();return;}
      if(physicalCalibrationUnavailable(last)){hide();physicalMessage("Physical V1 calibration requires explicit experimental hardware preview. Legacy guide not substituted.","warning");return;}
      const validCommand=valid(command),reverse=validCommand&&command.throttle<-.02,forward=validCommand&&command.throttle>=.02;
      frame.dataset.overlayMotion=forward?"forward":reverse?"reverse":"stopped";
      label(!validCommand?"Command unavailable":reverse?"Actual reverse guide hidden":forward?"Confirmed command, not measured motion":"Stationary reference, not measured motion",
        !validCommand?"—":reverse?"REV":forward?"FWD":"STOPPED");
      if(usesPhysical(last)){
        if(!freshPhysicalCamera(last)){hide();physicalMessage("Camera frame unavailable or stale","warning");return;}
        renderPhysical(command);
        rawGuide.setAttribute("hidden","");rawLighting?.hide();
        return;
      }
      hidePhysical();physicalMessage("");
      const calibration=unified?legacyCalibration(last):fixed;
      const opacity=typeof calibration.opacity==="number"&&Number.isFinite(calibration.opacity)?Math.min(1,Math.max(0,calibration.opacity)):fixed.opacity;
      if(validCommand&&!reverse&&(unified||forward)&&opacity>0&&window.PiSDOverlayGeometry){
        const g=window.PiSDOverlayGeometry.roadGuideGeometry({...command,settings:calibration,defaults:fixed,motorSettings:last.motor});
        const neutral=!forward;
        for(const [k,p] of Object.entries(paths))if(p){
          p.setAttribute("d",g[k]);
          const alpha=String(opacity*(k==="surfacePath"?(neutral ? .12 : .25):neutral ? .65 : 1));
          p.style.opacity=alpha;p.style.setProperty("--v17-guide-opacity",alpha);
          p.style.strokeDasharray=neutral&&k==="centerPath"?"6 8":"none";
        }
        for(const [id,point] of [["aiOverlayStartPoint",g.start],["aiOverlayEndpoint",g.end]]){const e=byId(id);if(e){e.setAttribute("cx",point.x);e.setAttribute("cy",point.y);e.style.opacity=String(opacity*(neutral?.65:1));}}
        actual?.removeAttribute("visibility");
        frame.dataset.v17GuideVisible="true";
        legacyLighting?.update({color:window.PiSDV17CorridorLighting.actualTone(last,command),visible:toggle?.getAttribute("aria-pressed")==="true",forward:forward&&freshPhysicalCamera(last),opacity,surfaceAlpha:opacity*(neutral?.012:.025)});
      }else {
        actual?.setAttribute("visibility","hidden");legacyLighting?.hide();
        frame.dataset.v17GuideVisible="false";
      }
      const fresh=ai.running===true&&ai.model_ready===true&&Boolean(ai.last_prediction_at_utc)&&typeof ai.camera_frame_age_s==="number"&&ai.camera_frame_age_s<=ai.camera_frame_timeout_s&&!ai.camera_frame_fault_latched;
      if(!showRaw||!fresh||!valid(raw)||raw.throttle<-.02){rawGuide.setAttribute("hidden","");rawLighting?.hide();return;}
      const g=window.PiSDOverlayGeometry.roadGuideGeometry({...raw,settings:calibration,defaults:fixed,motorSettings:last.motor});
      for(const p of rawGuide.querySelectorAll("path")){p.setAttribute("d",g[p.dataset.part]);p.style.opacity=String(opacity);}
      rawGuide.toggleAttribute("hidden",opacity===0);
      rawLighting?.update({color:"amber",visible:opacity>0,forward:raw.throttle>=.02,opacity,surfaceAlpha:opacity*.18});
    }
    let lastMotorTimestamp=null,paintRequest=null;
    function schedulePaint(){
      if(paintRequest!==null)return;
      paintRequest=requestAnimationFrame(()=>{paintRequest=null;render();});
    }
    window.PiSDV17AIDualGuide={observe(status,lost){
      const ai=status?.ai_mode||status?.ai||{},cmd=guideCommand(status);
      const timestamp=status?.motor?.last_command?.timestamp;
      // An earlier poll can finish after a later acknowledged motor command.
      // Never redraw it over the newer guide. Camera/connection loss still
      // wins immediately; missing timestamps are not invented.
      if(unified&&!lost&&status?.camera?.running===true&&Number.isFinite(timestamp)&&Number.isFinite(lastMotorTimestamp)&&timestamp<lastMotorTimestamp)return;
      if(stopBarrier){
        if(lost||ai.running!==false||!valid(cmd)||Math.abs(cmd.steering)>.001||Math.abs(cmd.throttle)>.001||!confirmedNeutral(status)){hide();return;}
        stopBarrier=false;
      }
      if(Number.isFinite(timestamp))lastMotorTimestamp=timestamp;
      last=status;offline=lost;
      if(lost||status?.camera?.running!==true||document.hidden||!valid(cmd)||cmd.throttle<0){render();return;}
      if(unified)schedulePaint();else render();
    }};
    rawToggle.addEventListener("click",()=>{showRaw=!showRaw;rawToggle.setAttribute("aria-pressed",String(showRaw));renderRawToggle();render();});
    for(const e of ["pagehide","blur","pisd:space-stop","pisd:v17-reset-input"])window.addEventListener(e,()=>{offline=true;hide();});
    document.addEventListener("visibilitychange",()=>{if(document.hidden){offline=true;hide();}});
    byId("aiStopAll")?.addEventListener("click",()=>{stopBarrier=true;offline=true;hide();});
    window.addEventListener("pisd:space-stop",()=>{stopBarrier=true;hide();});
    image.addEventListener("error",()=>{previewFailed=true;hide();});
    image.addEventListener("load",()=>{
      if(frame.dataset.previewMode==="live"&&image.naturalWidth>0&&new URL(image.currentSrc||image.src,location.href).pathname==="/video_feed"){previewFailed=false;render();}
    });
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
    if (predict && !unified) {
      predict.classList.add("v17-capture-button","v17-predict-button");
      predict.setAttribute("aria-label","Toggle AI prediction");
      predict.title = "Toggle live visual AI prediction (no motor authority)";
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
    // The session clock stays on the image even when capture buttons use
    // the narrow-screen rail. Do not recreate it on resize or mode change.
    frame.append(indicator);
    let readoutTimestamp=null;
    const format = value => typeof value === "number" && Number.isFinite(value) && Math.abs(value)<=1 ?
      (value>=0?"+":"") + value.toFixed(2) : "—";
    window.PiSDV17CapturePlacement = {
      observeMotor(status, offline) {
        const command = offline ? null : status?.motor?.last_command;
        const timestamp=command?.timestamp;
        if(unified&&!offline&&Number.isFinite(timestamp)&&Number.isFinite(readoutTimestamp)&&timestamp<readoutTimestamp)return;
        if(Number.isFinite(timestamp))readoutTimestamp=timestamp;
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
      // Unified cockpit anchors all interactive groups to the same stage.
      // Keep the original capture indicator inside the decoded image.
      const placement = unified ? "rail" : r.width>=700 && r.height>=340 ? "overlay" : "rail";
      if (frame.dataset.v17CapturePlacement===placement) return;
      const focused = document.activeElement;
      const keepFocus = dock.contains(focused) || indicator.contains(focused);
      frame.dataset.v17CapturePlacement = placement;
      if (unified) {dock.id="v17UnifiedCaptureDock";stage.append(dock);}
      else if (placement==="overlay") frame.append(dock);
      else frame.after(dock);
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
  if(unified){
    const filesLink=document.createElement("a");
    filesLink.className="pisd-front-link v17-saved-files-link";
    filesLink.href="/settings?layout=v17&return="+mode+"&category=saved";
    filesLink.textContent="Files";
    filesLink.setAttribute("aria-label","Saved recordings and snapshots");
    header.querySelector(".mdrv-actions").prepend(filesLink);
  }
  const arm = byId(manual ? "mdrvArm" : "aiEnableMotor");
  const feedback = document.createElement("span");
  feedback.setAttribute("role", "status");
  feedback.setAttribute("aria-live", "polite");
  feedback.hidden = true;
  // Keep the mode selector free of status lines. Surface exceptional
  // feedback alongside existing readiness, not beneath Manual/AI.
  feedback.className = "v17-authority-warning";
  readiness.append(feedback);
  function showAuthorityWarning(message, visuallyHidden=false) {
    feedback.classList.toggle("v17-visually-hidden",visuallyHidden);
    feedback.textContent = message || "";
    feedback.hidden = !message;
  }
  const stopButton=byId(manual?"mdrvStopTop":"aiStopAll");
  const routineAuthorityMessages = new Set([
    "Authority released; fresh acknowledgement required.",
    "Authority released; verify backend motor state.",
    "Space STOP confirmed; fresh acknowledgement required."
  ]);
  // One initial emulator claim per mode document; no automatic recovery
  // after STOP, loss of focus, faults, refusal or explicit input.
  let startupAvailable = true;
  const transition = window.PiSDV17TransitionFactory.create({
    fetchImpl: (...args) => window.fetch(...args),
    fenced: true,
    onAuthorityLost: message => {
      startupAvailable = false;
      if (arm) { arm.checked = false; arm.disabled = false; }
      window.dispatchEvent(new Event("pisd:v17-reset-input"));
      if (!routineAuthorityMessages.has(message)) showAuthorityWarning(message);
    },
    disarm: () => {
      startupAvailable = false;
      if (arm) { arm.checked = false; arm.disabled = true; }
      window.dispatchEvent(new Event("pisd:v17-reset-input"));
      document.body.dataset.pisdV17Transition = "locked";
    },
    status: (state, message) => {
      document.body.dataset.pisdV17Transition = state;
      nav?.setAttribute("aria-busy", String(state === "pending"));
      // Routine progress is not a header banner. Emergency STOP remains
      // immediate and locked until readback; its pending cue is a static
      // dashed outline on STOP, never a claim of confirmed neutral output.
      const emergencyPending=unified&&!manual&&state==="pending"&&
        message==="Space STOP sent — waiting for neutral confirmation.";
      if(unified&&!manual)stopButton?.setAttribute("aria-busy",String(emergencyPending));
      const routineModePause=unified&&document.body.dataset.v17AIActivationPending==="true"&&
        state==="pending"&&message==="Pausing driving — awaiting STOP.";
      showAuthorityWarning(state==="confirmed"||routineModePause ? "" : message,
        emergencyPending||(unified&&state==="pending"));
    },
    navigate: url => {
      if(unified&&new URL(url,location.href).pathname==="/settings")
        window.PiSDV17ManualPrediction?.rememberSettingsReturn();
      window.location.assign(url);
    },
  });
  window.PiSDV17Transition = transition;
  const guardedNavigationMessage = "Use a normal click to let PiSD confirm STOP before switching pages.";
  const isUnmodifiedPrimaryClick = event => event.type === "click" && event.button === 0 &&
    !event.metaKey && !event.ctrlKey && !event.shiftKey && !event.altKey;
  function blockAlternativeNavigation(event) {
    if (isUnmodifiedPrimaryClick(event)) return false;
    event.preventDefault();
    showAuthorityWarning(guardedNavigationMessage);
    return true;
  }
  // Physical claims require a fresh trusted, explicitly labelled operator
  // action. A native confirm dialog steals focus and triggers our STOP
  // handlers; use the deliberate action itself, never automatic consent.
  const physicalIntent=document.createElement("span");
  physicalIntent.className="v17-physical-intent"+(unified?" v17-visually-hidden":"");
  physicalIntent.textContent="Motors disabled · touch joystick to enable, then release and use fresh input. AI mode buttons explicitly activate driving.";
  physicalIntent.hidden=true;
  readiness.append(physicalIntent);
  let claimPending = false;
  function canRequest(status, offline = false) {
    const ai = status?.ai_mode || status?.ai || {};
    const motor = status?.motor;
    const state = document.body.dataset.pisdV17Transition;
    return Boolean(arm && !claimPending && !document.hidden && !offline &&
      document.body.dataset.v17AIOutputOpen !== "true" &&
      !["locked","pending","failed"].includes(state) &&
      status?.safety?.latched === false && ai.camera_frame_fault_latched !== true &&
      status?.isolated_actuator_recovery?.journal_blocked !== true &&
      ai.drive_output_enabled !== true &&
      typeof motor?.hardware_enabled === "boolean" &&
      (status?.hardware_requested!==true || (status.runtime_mode==="hardware" &&
        motor.adapter==="rpigpio" && motor.hardware_enabled===true && motor.hardware_requested===true &&
        motor.adapter_output_confirmed===true && motor.neutral_unconfirmed===false &&
        motor.actuator_fault_latched===false && motor.actuator_lifecycle_fault===false)) &&
      status?.camera?.running === true && Number(status.camera.frame_seq) > 0 &&
      frame.dataset.previewMode === "live");
  }
  function isEmulator(status) {
    return status?.runtime_mode === "emulator" && status.hardware_requested === false &&
      status.motor?.adapter === "emulator" && status.motor.hardware_enabled === false &&
      status.motor.hardware_requested === false;
  }
  async function requestClaim(status, virtualReady) {
      if (arm.checked) return true;
      claimPending = true;
      try {
        if (document.hidden) return false;
        // request() admits only trusted user input, and observe() invokes
        // this function only for independently verified virtual readiness.
        if(!virtualReady && status?.hardware_requested===true &&
           !(status.runtime_mode==="hardware"&&status.motor?.adapter==="rpigpio"&&status.motor.hardware_enabled===true))return false;
        arm.checked = false;
        arm.disabled = true;
        window.dispatchEvent(new Event("pisd:v17-reset-input"));
        const granted = await transition.claim({virtualReady});
        if (["locked","pending","failed"].includes(document.body.dataset.pisdV17Transition)) return false;
        arm.disabled = false;
        arm.checked = granted;
        showAuthorityWarning(granted ? "" : "Authority refused; check readiness or STOP before retrying.");
        if (granted) arm.dispatchEvent(new Event("change",{bubbles:true}));
        return granted;
      } finally {
        claimPending = false;
        if (!["locked","pending","failed"].includes(document.body.dataset.pisdV17Transition)) arm.disabled = false;
        // Reproject UI after the claim attempt; never replay the initiating input.
        if (!arm.checked) window.dispatchEvent(new Event("pisd:v17-reset-input"));
      }
    }
  window.PiSDV17DriveAuthority = {
    canRequest,
    hasVirtualAuthority: transition.hasVirtualAuthority,
    // Ordinary pointer release may preserve a previously explicit claim.
    // Never use this predicate to create authority or authorize a new input.
    releaseKind(status, offline=false) {
      if(!unified || !arm?.checked || !transition.hasAuthority() || offline || document.hidden) return null;
      if(transition.hasVirtualAuthority())return "virtual";
      const ai=status?.ai_mode||status?.ai;
      if(status?.runtime_mode==="hardware" && status.hardware_requested===true &&
         status.emulator===null && status.safety?.latched===false &&
         ai?.camera_frame_fault_latched===false && ai.drive_output_enabled===false &&
         window.PiSDV17TransitionFactory.physicalMotorVerified(status.motor))return "physical";
      return null;
    },
    observe(status, offline = false) {
      const physical=status?.runtime_mode==="hardware"&&status.hardware_requested===true;
      const available=physical&&canRequest(status,offline)&&!arm?.checked;
      physicalIntent.hidden=!available;
      if(physical){
        pad?.setAttribute("aria-label",available?"Enable physical motors with first deliberate input; release then use fresh joystick input":"Driving joystick. Release to stop. Space sends STOP.");
        for(const button of document.querySelectorAll("#v17DrivingModeDock [data-drive-mode]")){
          if(!button.dataset.physicalIntentLabel)button.dataset.physicalIntentLabel=button.getAttribute("aria-label")||"AI drive";
          const label=button.dataset.physicalIntentLabel;
          button.setAttribute("aria-label",button.getAttribute("aria-pressed")==="true"?"Deactivate "+label:"Enable motors and activate "+label);
        }
      }
      // Restart-capable qualification requires a fresh deliberate action,
      // even on clean startup or immediately after explicit recovery.
      if (status?.isolated_actuator_recovery) startupAvailable = false;
      if (!startupAvailable) return;
      const ai = status?.ai_mode || status?.ai || {};
      if (offline || status?.safety?.latched === true || ai.camera_frame_fault_latched === true) {
        startupAvailable = false;
        return;
      }
      if (!isEmulator(status) || !canRequest(status, offline)) return;
      // No input or AI start is replayed. Only neutral lease acquisition.
      startupAvailable = false;
      void requestClaim(status, true);
    },
    async request(event, status, offline = false) {
      if (event?.isTrusted !== true || event.repeat || !canRequest(status, offline)) return false;
      startupAvailable = false;
      return requestClaim(status, isEmulator(status) && !status?.isolated_actuator_recovery);
    }
  };
  window.addEventListener("pisd:space-stop", () => {
    startupAvailable = false;
    transition.clearAuthority();
    if (arm) arm.checked = false;
    window.dispatchEvent(new Event("pisd:v17-reset-input"));
    showAuthorityWarning("STOP requested; confirm backend status.",unified&&!manual);
  });
  const abandon = () => { startupAvailable = false; transition.abandon(); };
  window.addEventListener("pagehide", abandon);
  document.addEventListener("visibilitychange", () => { if (document.hidden) abandon(); });
  window.addEventListener("blur", abandon);
  for (const link of [...(nav?.querySelectorAll("a")||[]), ...header.querySelectorAll("a.pisd-front-link")]) {
    for (const type of ["auxclick", "contextmenu", "dragstart"]) {
      link.addEventListener(type, blockAlternativeNavigation);
    }
    link.addEventListener("click", event => {
      if (blockAlternativeNavigation(event)) return;
      event.preventDefault();
      if (link.getAttribute("aria-current") === "page") return;
      if(unified&&new URL(link.href,location.href).pathname==="/settings")window.PiSDV17ManualPrediction?.stop();
      void transition.switchTo(link.href);
    });
  }

  // RS01–RS10: one presentation owner, measured inside the iframe.
  // Classify the available viewport, not a device name or the host screen.
  const modeDock=byId("v17DrivingModeDock");
  // Decoration only. The existing driving-mode controller owns readback,
  // admission, pending/refusal/STOP and all input. Reuse the layout measure.
  // Use actual glyph coordinates from the existing corridor masks; the
  // original mask remains the static icon for idle/reduced-motion/contrast.
  // The overlay is decorative, never a second guide or input control.
  const guideShapes={
    actual:{paths:["M6 22 10 2","M18 22 14 2","M12 20V4"],nodes:[[10,2],[14,2],[12,4]],stroke:2,node:.8},
    raw:{paths:["M10 3H7L4 6V9L2 11V15L5 18V20L9 22L12 19L15 22L19 20V18L22 15V11L20 9V6L17 3H14L12 5Z","M12 5V19","M7 3V9L9 11V14.9","M17 3V9L15 11V14.9","M2 12H4.9","M22 12H19.1"],nodes:[[6,12],[18,12],[9,16],[15,16]],stroke:1.35,node:1.1}
  };
  if(unified)for(const button of stage.querySelectorAll(".v17-command-guide-toggle,.v17-raw-guide-toggle:not(.v17-predict-button)")){
    const shape=guideShapes[button.classList.contains("v17-command-guide-toggle")?"actual":"raw"];
    // Controllers write only this label, never replace the decorative SVG.
    const label=document.createElement("span");label.dataset.v17GuideLabel="";
    label.className="v17-visually-hidden";label.textContent=button.textContent;
    button.textContent="";button.append(label);
    const energy=document.createElement("span");energy.className="v17-guide-energy";
    energy.setAttribute("aria-hidden","true");button.append(energy);
    const make=(tag,attrs,parent)=>{
      const el=document.createElementNS("http://www.w3.org/2000/svg",tag);
      for(const [k,v] of Object.entries(attrs))el.setAttribute(k,String(v));
      parent.append(el);return el;
    };
    const icon=make("svg",{viewBox:"0 0 24 24","aria-hidden":"true",focusable:"false",class:"v17-guide-active-trace",fill:"none",stroke:"currentColor","stroke-width":shape.stroke,"stroke-linecap":"round","stroke-linejoin":"round"},button);
    shape.paths.forEach((d,i)=>{
      for(const [cls,width] of [["soft",3],["core",1.3]])
        make("path",{d,pathLength:1,"stroke-width":width,class:"v17-trace-"+cls,style:"--v17-trace-delay:"+(-i*.35)+"s"},icon);
    });
    shape.nodes.forEach(([cx,cy],i)=>{
      const style="--v17-trace-delay:"+(-(i+1)*.35)+"s";
      make("ellipse",{cx,cy,rx:shape.node*2.6,ry:shape.node*2.6,stroke:"none",class:"v17-node-halo",style},icon);
      make("circle",{cx,cy,r:shape.node,stroke:"none",fill:"currentColor",class:"v17-guide-terminal",style},icon);
    });
  }
  const lightButtons=unified&&modeDock?[...modeDock.querySelectorAll("[data-drive-mode]")]:[];
  for(const button of lightButtons){
    for(const cls of ["v17-mode-light-face","v17-mode-light-bloom","v17-mode-particle v17-mode-particle-teal","v17-mode-particle v17-mode-particle-amber"]){
      const layer=document.createElement("span");
      layer.className=cls;layer.setAttribute("aria-hidden","true");button.append(layer);
    }
    // The approved second light layer is clipped to the exact border.
    const rim=document.createElement("span");rim.className="v17-mode-rim";
    rim.setAttribute("aria-hidden","true");button.append(rim);
    for(const color of ["teal","amber"]){
      const light=document.createElement("span");
      light.className="v17-mode-rim-particle v17-mode-rim-"+color;rim.append(light);
    }
  }
  function measureModeLighting(){
    for(const button of lightButtons){
      const rect=button.getBoundingClientRect(),style=getComputedStyle(button);
      const w=rect.width,h=rect.height,left=parseFloat(style.borderLeftWidth),top=parseFloat(style.borderTopWidth);
      const right=parseFloat(style.borderRightWidth),bottom=parseFloat(style.borderBottomWidth);
      const radius=style.borderTopLeftRadius.split(/\s+/)[0];
      const outerRadius=radius.endsWith("%")?Math.min(w,h)*parseFloat(radius)/100:parseFloat(radius);
      if(![w,h,left,top,right,bottom,outerRadius].every(Number.isFinite)||w<=0||h<=0||
         Math.abs(w-h)>.5||Math.max(left,top,right,bottom)-Math.min(left,top,right,bottom)>.01){
        button.removeAttribute("data-v17-light-path-ready");continue;
      }
      // Coordinates are in the actual border box, not an enlarged overlay.
      // The decorative particle origin compensates for the padding-box origin.
      const x=left/2,y=top/2,X=w-right/2,Y=h-bottom/2;
      const r=Math.max(0,Math.min(outerRadius-left/2,(X-x)/2,(Y-y)/2));
      const path=r>0
        ? `M${x+r} ${y}H${X-r}A${r} ${r} 0 0 1 ${X} ${y+r}V${Y-r}A${r} ${r} 0 0 1 ${X-r} ${Y}H${x+r}A${r} ${r} 0 0 1 ${x} ${Y-r}V${y+r}A${r} ${r} 0 0 1 ${x+r} ${y}Z`
        : `M${x} ${y}H${X}V${Y}H${x}Z`;
      const mask=`<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${w} ${h}"><rect x="${x}" y="${y}" width="${X-x}" height="${Y-y}" rx="${r}" fill="none" stroke="white" stroke-width="2"/></svg>`;
      const values={"--v17-light-path":`path("${path}")`,"--v17-light-left":`${-left}px`,"--v17-light-top":`${-top}px`,"--v17-light-diameter":`${w*36/66}px`,"--v17-rim-diameter":`${w*24/66}px`,"--v17-light-width":`${w}px`,"--v17-light-height":`${h}px`,"--v17-rim-mask":`url("data:image/svg+xml,${encodeURIComponent(mask)}")`};
      for(const [name,value] of Object.entries(values))if(button.style.getPropertyValue(name)!==value)button.style.setProperty(name,value);
      if(button.dataset.v17LightPathReady!=="true")button.dataset.v17LightPathReady="true";
    }
  }
  if(unified){
    for(const notice of stage.querySelectorAll("#v17CorridorControls .v17-manual-prediction-status,#v17CorridorControls .v17-live-physical-note")){
      notice.classList.add("v17-responsive-guide-notice");
      readiness.append(notice);
    }
  }
  const px=(el,name,value)=>{
    const next=Math.round(value)+"px";
    if(el.style.getPropertyValue(name)!==next)el.style.setProperty(name,next);
  };
  const unit=(value,min,max)=>Math.max(min,Math.min(max,value));
  const profile=(width,height)=>{
    // 1024px tablets and narrow embedded windows are compact; 1366x768
    // laptops are large. A short landscape window is independently compact.
    const compact=Math.max(unit((1280-width)/256,0,1),unit((650-height)/170,0,1));
    return .14+.04*compact;
  };
  // A resize during a captured pointer gesture invalidates its geometry.
  // Reuse the real controller's pointercancel/neutral path; never synthesize
  // pointerdown, motion, AI start, enable or a replacement authority claim.
  const gestures=new Map();
  const rectFor=el=>{const r=el.getBoundingClientRect();return [r.left,r.top,r.width,r.height];};
  const changed=(a,b)=>a.some((v,i)=>Math.abs(v-b[i])>1);
  function cancelChangedGesture(el){
    const active=gestures.get(el);
    if(!active)return false;
    if(!el.hasPointerCapture(active.id)){gestures.delete(el);return false;}
    if(!el.hidden&&!changed(active.rect,rectFor(el)))return false;
    gestures.delete(el);
    el.dispatchEvent(new PointerEvent("pointercancel",{pointerId:active.id,bubbles:true}));
    if(el.hasPointerCapture(active.id))el.releasePointerCapture(active.id);
    return true;
  }
  if(unified)for(const el of [pad,byId("v17ManualThrottlePad")].filter(Boolean)){
    el.addEventListener("pointerdown",event=>{
      if(event.isTrusted&&!gestures.has(el))gestures.set(el,{id:event.pointerId,rect:rectFor(el)});
    },true);
    el.addEventListener("pointermove",event=>{
      if(gestures.get(el)?.id===event.pointerId&&cancelChangedGesture(el)){
        event.preventDefault();event.stopImmediatePropagation();
      }
    },true);
    for(const type of ["pointerup","pointercancel","lostpointercapture"]){
      el.addEventListener(type,event=>{if(gestures.get(el)?.id===event.pointerId)gestures.delete(el);},true);
    }
  }
  const measure = () => {
    if(unified){
      const vw=document.documentElement.clientWidth;
      const vh=document.documentElement.clientHeight;
      const ratio=profile(vw,vh);
      // The header uses an independent viewport reference to avoid a
      // feedback loop: header height changes stage height, not vice versa.
      px(document.body,"--v17-header-control",Math.max(44,Math.round(Math.min(vw,vh)*ratio*.62)));
      // Scrollable fallback content must not inflate its own sizing basis.
      const w=stage.clientWidth;
      const h=Math.max(0,vh-Math.ceil(header.getBoundingClientRect().height));
      if(w>0){
        const preferred=Math.max(44,Math.round(Math.min(w,h)*ratio));
        const preferredJoy=Math.max(88,Math.round(h*.45));
        const corridor=byId("v17CorridorControls"),authority=byId("v17AuthorityControls");
        const visibleWarning=!!corridor?.querySelector('.v17-manual-prediction-status[data-tone="warning"]:not([hidden]):not(.v17-visually-hidden),.v17-live-physical-note[data-tone="warning"]:not([hidden]):not(.v17-visually-hidden)');
        const cameraWarning=!cameraNotice.hidden&&cameraNotice.dataset.state==="error"&&!!cameraNotice.textContent.trim();
        const recoveryVisible=!!authority&&[...authority.children].some(el=>!el.hidden&&getComputedStyle(el).display!=="none");
        const corridorCount=Math.max(1,corridor?.querySelectorAll("button:not([hidden])").length||0);
        const safeBottom=Math.max(0,parseFloat(getComputedStyle(stage).getPropertyValue("--v17-safe-bottom"))||0);
        function geometry(b){
          const gap=Math.max(6,Math.round(b*.18));
          const edge=Math.max(8,Math.round(b*.22));
          const modeWidth=3*b+2*gap;
          const side=Math.floor((w-modeWidth)/2-2*edge-gap);
          const stacked=w<660||side<Math.max(88,b+2*gap);
          const horizontal=stacked||h<4.5*b+4*gap+2*edge;
          const captureWidth=(horizontal?2*b+gap:b)+2*gap;
          const captureHeight=(horizontal?b:2*b+gap)+Math.max(44,Math.round(b*.7))+2*gap;
          const bottomReserve=stacked?b+2*gap:0;
          const availableHeight=h-bottomReserve-2*edge-safeBottom;
          const joySpace=stacked?w-captureWidth-3*edge-gap:side;
          const joy=Math.floor(Math.min(preferredJoy,joySpace,availableHeight-b-gap));
          const captureFits=stacked?captureWidth+88+3*edge+gap<=w:captureWidth<=side;
          const fits=modeWidth+2*edge<=w&&corridorCount*b+(corridorCount-1)*gap+2*edge<=w&&captureFits&&joy>=88&&
            availableHeight>=b+gap+captureHeight;
          return {b,gap,edge,stacked,horizontal,joy,side,captureWidth,bottomReserve,availableHeight,fits};
        }
        let layout=geometry(preferred);
        // Only reduce the preferred size when the rearranged controls
        // cannot fit. The floor remains a real 44 CSS px target.
        while(!layout.fits&&layout.b>44)layout=geometry(layout.b-1);
        const flow=!layout.fits||h<285||cameraWarning||recoveryVisible;
        if(flow){
          layout=geometry(preferred);
          while(layout.b>44&&3*layout.b+2*layout.gap+2*layout.edge>w)layout=geometry(layout.b-1);
        }
        const {b,gap,edge,stacked,horizontal,side,bottomReserve,availableHeight}=layout;
        const half=Math.floor((w-2*edge-gap)/2);
        const flowSingle=half<Math.max(88,b+2*gap);
        const flowHorizontal=half>=2*b+3*gap;
        const size=flow?Math.max(88,Math.min(preferredJoy,flowSingle?w-2*edge:half)):Math.max(88,layout.joy);
        const captureLimit=flow?(flowSingle?w-2*edge:half):stacked?w-size-3*edge-gap:side;
        stage.dataset.v17ControlLayout=flow?"flow":stacked?"stacked":"aligned";
        stage.dataset.v17FlowColumns=flowSingle?"single":"pair";
        stage.dataset.v17CaptureLayout=(flow?flowHorizontal:horizontal)?"horizontal":"vertical";
         stage.dataset.v17AuthorityPlacement=availableHeight-size>=b+2*gap?"side":"top";
        stage.dataset.v17SizingProfile=ratio>=.1799?"compact":ratio<=.1401?"large":"transition";
        px(stage,"--v17-icon-size",b);
        px(stage,"--v17-icon-gap",gap);
        px(stage,"--v17-edge",edge);
        px(stage,"--v17-joystick-size",size);
        px(stage,"--v17-joystick-height",size);
        px(stage,"--v17-capture-limit",Math.max(44,captureLimit));
        px(stage,"--v17-capture-height-limit",Math.max(b+44,availableHeight-b-gap));
        px(stage,"--v17-bottom-reserve",bottomReserve);
      }
    }
    const headerHeight=Math.ceil(header.getBoundingClientRect().height);
    px(document.body,"--v17-header-height",headerHeight);
    // ScrollIntoView and keyboard focus must target the visible area below
    // sticky STOP, whether the body or viewport owns the scroll.
    if(unified)px(document.documentElement,"--v17-responsive-scroll-top",headerHeight);
    if(modeDock)px(stage,"--v17-mode-dock-height",Math.ceil(modeDock.getBoundingClientRect().height));
    if(unified){measureModeLighting();window.PiSDV17CorridorLighting?.measure();}
    for(const el of gestures.keys())cancelChangedGesture(el);
  };
  measure();
  const observer = new ResizeObserver(measure);
  const statusNodes=unified?[cameraNotice,...header.querySelectorAll(".v17-responsive-guide-notice"),...stage.querySelectorAll("#v17AuthorityControls > *")]:[];
  const statusObserver=unified?new MutationObserver(measure):null;
  function observeLayout(){
    observer.observe(header);
    if(modeDock)observer.observe(modeDock);
    if(unified){
      observer.observe(stage);
      for(const id of ["v17CorridorControls","v17AuthorityControls","v17UnifiedCaptureDock"]){
        const el=byId(id);if(el)observer.observe(el);
      }
      for(const el of statusNodes)statusObserver.observe(el,{attributes:true,attributeFilter:["hidden","data-tone","data-state"],childList:el===cameraNotice});
    }
  }
  const cancelScrolledGestures=()=>{for(const el of gestures.keys())cancelChangedGesture(el);};
  observeLayout();
  window.addEventListener("resize",measure);
  window.addEventListener("scroll",cancelScrolledGestures,true);
  window.addEventListener("pagehide", () => {
    observer.disconnect();statusObserver?.disconnect();captureObserver?.disconnect();
    window.removeEventListener("resize",measure);
    window.removeEventListener("scroll",cancelScrolledGestures,true);
  });
  // BFCache restoration must reattach the presentation observer, not a
  // controller or a stream. Existing controllers own lifecycle/STOP.
  window.addEventListener("pageshow", event => {
    if (event.persisted) {
      observeLayout();
      window.addEventListener("resize",measure);
      window.addEventListener("scroll",cancelScrolledGestures,true);
      captureObserver?.observe(frame);
      measure(); placeCapture();
    }
  });
  document.body.dataset.pisdV17Ready = "true";
})();
