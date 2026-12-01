/* V17 AI output: explicit scoped CAS settings editor; no motor writes. */
(()=>{
  "use strict";
  const $=id=>document.getElementById(id),panel=$("v17AIOutputPanel"),open=$("v17AIOutputOpen");
  if(!panel||!open)return;
  const stage=$("v17CameraStage"),close=$("v17AIOutputClose"),save=$("v17AIOutputSave"),reload=$("v17AIOutputReload"),status=$("v17AIOutputStatus");
  const fields=[...panel.querySelectorAll("[data-output-field]")];
  const backdrop=$("v17AIOutputBackdrop"),modelSelect=$("v17PopupModelSelect"),modelLoad=$("v17PopupModelLoad"),modelState=$("v17PopupModelState");
  let modelListKnown=false,modelIds=new Set();
  let confirmed=null,busy=false,uncertain=false,opening=false,neutralConfirmed=false;
  const safetyNote=$("v17AIOutputSafetyNote");
  const baseline=new Map();
  const read=el=>el.type==="checkbox"?el.checked:el.tagName==="SELECT"?el.value:el.value===""?undefined:Number(el.value);
  const draft=()=>Object.fromEntries(fields.filter(el=>JSON.stringify(read(el))!==baseline.get(el.dataset.outputField)).map(el=>["ai_mode."+el.dataset.outputField,read(el)]));
  function message(text,tone="neutral"){status.textContent=text;status.dataset.tone=tone;}
  function render(){
    const locked=busy||uncertain||!confirmed||!neutralConfirmed;
    fields.forEach(el=>el.disabled=locked);
    modelSelect.disabled=locked||!modelListKnown||!modelIds.size;
    modelLoad.disabled=locked||!modelListKnown||!modelIds.has(modelSelect.value)||Object.keys(draft()).length>0;
    modelLoad.title=Object.keys(draft()).length?"Save or discard the limit changes before loading a model.":"Load the selected model without starting AI.";
    for(const row of panel.querySelectorAll(".v17-output-row")){
      const el=row.querySelector("[data-output-field]");
      row.dataset.changed=String(JSON.stringify(read(el))!==baseline.get(el.dataset.outputField));
      const slider=row.querySelector("[data-output-slider]");
      if(slider){slider.disabled=locked;if(el.value!=="")slider.value=el.value;}
    }
    save.disabled=locked||!Object.keys(draft()).length;
    reload.disabled=busy||opening;close.disabled=busy||opening||(neutralConfirmed&&uncertain);
    reload.textContent=neutralConfirmed?"Reload":"Retry STOP";
    open.disabled=opening||busy;
    safetyNote.textContent=neutralConfirmed?"Driving paused. Changes apply only after Save.":"STOP acknowledgement required before editing.";
  }
  async function api(path,body,timeout=10000){
    const headers=body===undefined?{}:{"Content-Type":"application/json","X-PiSD-Settings-Transaction":"1"};
    const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),timeout);
    try{
      const res=await fetch(path,{method:body===undefined?"GET":"POST",headers,body:body===undefined?undefined:JSON.stringify(body),cache:"no-store",signal:controller.signal});
      const data=await res.json();
      if(!res.ok||data.ok!==true)throw Object.assign(new Error(data.message||"Backend rejected request"),{payload:data,httpStatus:res.status});
      return data;
    }finally{clearTimeout(timer);}
  }
  function adopt(data){
    if(!data.settings?.ai_mode)throw Error("Settings readback missing");
    confirmed=data.settings;uncertain=false;baseline.clear();
    for(const el of fields){
      const value=confirmed.ai_mode[el.dataset.outputField];
      if(el.type==="checkbox"){
        if(typeof value!=="boolean")throw Error("Invalid saved boolean");
        el.checked=value;
      }else if(el.tagName==="SELECT"){
        if(![...el.options].some(o=>o.value===value))throw Error("Unsupported saved output mode");
        el.value=value;
      }else{
        if(typeof value!=="number"||!Number.isFinite(value))throw Error("Invalid saved number");
        el.value=String(value);
      }
      baseline.set(el.dataset.outputField,JSON.stringify(read(el)));
    }
  }
  function showModelState(ai){
    modelState.textContent=ai?.model_ready===true&&ai.model_id?"Ready: "+ai.model_id:ai?.model_loaded===true?"Loaded but not ready: "+(ai.model_id||"unknown"):"No ready model";
  }
  async function refreshModelList(){
    modelListKnown=false;modelIds.clear();
    modelSelect.replaceChildren(new Option("Checking models…",""));
    modelState.textContent="Model status unverified.";
    try{
      const [list,current]=await Promise.all([api("/api/ai/models"),api("/api/ai/status")]);
      if(!Array.isArray(list.models)||!current.ai)throw Error("Model readback missing");
      modelIds=new Set(list.models.filter(item=>typeof item.id==="string"&&item.id).map(item=>item.id));
      modelSelect.replaceChildren(new Option(modelIds.size?"Select a model":"No models available",""));
      for(const id of modelIds)modelSelect.append(new Option(id,id));
      if(modelIds.has(current.ai.model_id))modelSelect.value=current.ai.model_id;
      modelListKnown=true;showModelState(current.ai);
    }catch(error){
      modelSelect.replaceChildren(new Option("Model list unavailable",""));
      modelState.textContent="Model list unavailable: "+String(error.message||error);
    }
  }
  async function loadSelectedModel(event){
    if(!event.isTrusted||busy||opening||uncertain||!neutralConfirmed||!confirmed||!modelListKnown||!modelIds.has(modelSelect.value)||Object.keys(draft()).length)return;
    const id=modelSelect.value;
    busy=true;render();message("Checking neutral output…");
    try{
      const current=await api("/api/ai/status");
      if(!window.PiSDV17TransitionFactory.neutralAck(current))throw Error("Neutral output not confirmed; use STOP.");
      const latest=await api("/api/settings?layout=v17");
      if(JSON.stringify(latest.settings)!==JSON.stringify(confirmed))throw Error("Saved settings changed; reload before loading.");
      message("Loading model…");
      const result=await api("/api/ai/load-model",{model_id:id},60000);
      const verified=await api("/api/ai/status"),saved=await api("/api/settings?layout=v17");
      if(result.saved!==true||verified.ai?.model_id!==id||verified.ai.model_ready!==true||saved.settings?.ai_mode?.model_id!==id||
         !window.PiSDV17TransitionFactory.neutralAck(verified))throw Error("Model load or saved selection not confirmed.");
      adopt(saved);showModelState(verified.ai);
      message("Model loaded and selection saved.","good");
    }catch(error){
      // A timeout or ambiguous result may still have changed the active
      // model. Require readback before restoring editable controls.
      uncertain=true;modelListKnown=false;
      modelState.textContent="Model outcome unverified; reload to check.";
      message("Load not confirmed: "+String(error.message||error),"error");
    }finally{busy=false;render();}
  }
  async function load(confirmDiscard=false){
    if(busy||!neutralConfirmed)return;
    if(confirmDiscard&&confirmed&&Object.keys(draft()).length&&!window.confirm("Discard AI output draft and reload saved settings?"))return;
    busy=true;render();message("Loading saved settings…");
    try{adopt(await api("/api/settings?layout=v17"));await refreshModelList();message("Saved settings loaded.");}
    catch(e){uncertain=true;message("Readback unavailable: "+e.message,"error");}
    finally{busy=false;render();}
  }
  async function confirmNeutral(){
    if(opening||busy)return;
    opening=true;neutralConfirmed=false;render();
    message("Confirming STOP…");
    try{
      const transition=window.PiSDV17Transition;
      if(!transition||!await transition.pause()){
        message("STOP not confirmed. Editing is locked. Retry STOP or use emergency STOP.","error");
        return;
      }
      neutralConfirmed=true;confirmed=null;baseline.clear();uncertain=false;
      await load();
    }catch(e){message("STOP not confirmed: "+e.message,"error");}
    finally{opening=false;render();close.focus();}
  }
  async function showPanel(){
    if(opening||busy||!panel.hidden)return;
    if(document.body.dataset.v17Unified==="true"){
      if(window.PiSDV17DrivingModes?.isActive()){
        window.PiSDV17DrivingModes.settingsRefused();return;
      }
      opening=true;render();
      try{
        const current=await api("/api/ai/status");
        if(current.ai?.drive_output_enabled!==false||window.PiSDV17DrivingModes?.isActive()){
          window.PiSDV17DrivingModes?.settingsRefused();return;
        }
      }catch(_){window.PiSDV17DrivingModes?.settingsRefused();return;}
      finally{opening=false;render();}
    }
    document.body.dataset.v17AIOutputOpen="true";
    stage.inert=true;
    panel.hidden=false;backdrop.hidden=false;open.setAttribute("aria-expanded","true");
    confirmed=null;baseline.clear();uncertain=false;neutralConfirmed=false;
    render();
    await confirmNeutral();
  }
  function closePanel(){
    if(busy||opening||(neutralConfirmed&&uncertain))return;
    if(confirmed&&Object.keys(draft()).length&&!window.confirm("Discard unsaved AI output changes?"))return;
    panel.hidden=true;backdrop.hidden=true;stage.inert=false;delete document.body.dataset.v17AIOutputOpen;
    open.setAttribute("aria-expanded","false");open.focus();
  }
  async function apply(){
    if(busy||uncertain||!confirmed||!neutralConfirmed)return;
    const changes=draft();
    for(const el of fields){
      if(Object.prototype.hasOwnProperty.call(changes,"ai_mode."+el.dataset.outputField)&&(!el.checkValidity()||read(el)===undefined)){
        if(el.closest("details"))el.closest("details").open=true;
        if(el.closest(".v17-output-row")?.hidden){message("Invalid hidden setting; select its mode or reload the draft.","error");return;}
        message("Invalid value: "+(el.labels?.[0]?.textContent||el.dataset.outputField),"error");el.focus();return;
      }
    }
    if(!Object.keys(changes).length)return;
    busy=true;render();message("Saving…");
    try{
      const result=await api("/api/settings/apply",{expected:confirmed,changes});
      const verified=await api("/api/settings?layout=v17");
      if(result.ok!==true||JSON.stringify(result.settings)!==JSON.stringify(verified.settings))throw Error("Saved readback differs");
      adopt(verified);message("AI output settings saved.","good");
    }catch(e){
      uncertain=e.payload?.rollback_confirmed!==true&&e.httpStatus!==400;
      message("Save not confirmed: "+e.message+(uncertain?" Reload before closing or retrying.":" Draft retained."),"error");
    }finally{busy=false;render();}
  }
  open.onclick=()=>panel.hidden?showPanel():closePanel();close.onclick=closePanel;
  backdrop.onclick=closePanel;
  reload.onclick=()=>neutralConfirmed?load(true):confirmNeutral();save.onclick=apply;
  modelSelect.onchange=render;modelLoad.onclick=loadSelectedModel;
  fields.forEach(el=>el.addEventListener("input",()=>{message(Object.keys(draft()).length+" unsaved changes");render();}));
  for(const slider of panel.querySelectorAll("[data-output-slider]"))slider.oninput=()=>{
    const el=fields.find(e=>e.dataset.outputField===slider.dataset.outputSlider);
    el.value=slider.value;el.dispatchEvent(new Event("input",{bubbles:true}));
  };
  document.addEventListener("keydown",e=>{if(!panel.hidden&&e.key==="Escape"){e.preventDefault();closePanel();}},true);
  document.addEventListener("click",e=>{
    if(panel.hidden&&!opening)return;
    if(e.target.closest("a[href]")){e.preventDefault();e.stopImmediatePropagation();message("Close AI output before switching pages.","warning");}
  },true);
  window.addEventListener("beforeunload",e=>{if(!panel.hidden&&(busy||uncertain||confirmed&&Object.keys(draft()).length)){e.preventDefault();e.returnValue="";}});
  render();
  // This deep link only opens the editor and requests STOP; never starts AI.
  if(new URLSearchParams(location.search).get("output")==="1")void showPanel();
})();

/* Manual-throttle candidate: held input only, one sequential request at a time,
   no automatic resume after release, authority loss, timeout or STOP. */
(()=>{
  "use strict";
  const pad=document.getElementById("v17ManualThrottlePad");if(!pad)return;
  const knob=document.getElementById("v17ManualThrottleKnob"),out=document.getElementById("v17ManualThrottleValue");
  const old=document.getElementById("aiManualDrivePad");
  let eligible=false,selected=false,pointer=null,key=null,desired=0,sent=0,timer=null,inFlight=false,releasePending=false,epoch=0;
  function paint(v){knob.style.top=(96-v*92)+"%";out.textContent=Math.round(v*100)+"%";}
  function reset(){epoch++;clearTimeout(timer);timer=null;pointer=key=null;desired=sent=0;releasePending=false;paint(0);}
  function emergency(){reset();eligible=false;pad.setAttribute("aria-disabled","true");void window.PiSDV17Transition?.spaceStop();}
  async function send(){
    clearTimeout(timer);timer=null;
    if(inFlight||!eligible)return;
    const stamp=epoch,value=releasePending?0:desired;
    if(value===0&&sent===0&&!releasePending)return;
    inFlight=true;
    const abort=new AbortController(),watch=setTimeout(()=>abort.abort(),700);
    try{
      const res=await window.PiSDV17Transition.request("/api/ai/manual-throttle",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({throttle:value,safety_ack:true,enable_motor_output:true}),signal:abort.signal});
      const data=await res.json();
      if(stamp!==epoch)return;
      if(!res.ok||data.ok!==true)throw Error("Manual throttle refused");
      sent=value;
      if(value===0)releasePending=false;
    }catch(e){if(stamp===epoch)emergency();}
    finally{
      clearTimeout(watch);inFlight=false;
      if(eligible&&stamp===epoch){
        if(releasePending||desired!==sent)void send();
        else if(desired!==0&&(pointer!==null||key!==null))timer=setTimeout(send,80);
      }
    }
  }
  function update(v){desired=Math.max(0,Math.min(1,v));paint(desired);void send();}
  function release(){
    pointer=key=null;desired=0;paint(0);clearTimeout(timer);timer=null;
    // Always queue a zero behind any in-flight nonzero request.
    if(eligible&&(inFlight||sent!==0)){releasePending=true;void send();}
  }
  function value(e){const rect=pad.getBoundingClientRect();return 1-(e.clientY-rect.top)/Math.max(1,rect.height);}
  pad.addEventListener("pointerdown",e=>{
    if(!e.isTrusted||!eligible||releasePending||inFlight||pointer!==null||key!==null||e.button!==0)return;
    e.preventDefault();pointer=e.pointerId;pad.setPointerCapture(pointer);update(value(e));
  });
  pad.addEventListener("pointermove",e=>{if(e.pointerId===pointer)update(value(e));});
  for(const event of ["pointerup","pointercancel","lostpointercapture"])pad.addEventListener(event,e=>{if(e.pointerId===pointer)release();});
  document.addEventListener("keydown",e=>{
    if(!eligible||releasePending||inFlight||!e.isTrusted||e.key!=="ArrowUp"||e.repeat||pointer!==null||key!==null)return;
    if(document.activeElement!==pad&&document.activeElement!==document.body)return;
    e.preventDefault();key=e.key;update(1);
  },true);
  document.addEventListener("keyup",e=>{if(e.key===key){e.preventDefault();release();}},true);
  for(const event of ["pisd:v17-reset-input","pisd:space-stop","pagehide","blur"])window.addEventListener(event,()=>{eligible=false;reset();pad.setAttribute("aria-disabled","true");});
  document.addEventListener("visibilitychange",()=>{if(document.hidden){eligible=false;reset();}});
  window.PiSDV17ManualThrottle={observe(status,offline){
    const ai=status?.ai_mode||status?.ai||{};
    const next=ai.settings?.output_mode==="steering_manual_throttle";
    const ready=Boolean(next&&!offline&&!document.hidden&&document.body.dataset.v17AIOutputOpen!=="true"&&status?.runtime_mode==="emulator"&&status.hardware_requested===false&&status.motor?.adapter==="emulator"&&status.motor.hardware_enabled===false&&status.motor.hardware_requested===false&&status.safety?.latched===false&&ai.running===true&&ai.drive_output_enabled===true&&document.getElementById("aiEnableMotor")?.checked);
    if(!ready&&eligible&&(desired!==0||sent!==0)){emergency();}
    if(!ready)reset();
    eligible=ready;selected=next;
    const unified=document.body.dataset.v17Unified==="true";
    const active=unified?Boolean(next&&ai.drive_output_enabled===true):selected;
    document.body.dataset.v17ManualThrottleSelected=String(active);
    pad.hidden=!active;pad.setAttribute("aria-disabled",String(!eligible));
    if(old)old.hidden=unified?Boolean(ai.drive_output_enabled===true):selected;
  }};
})();

/* Unified AI drive toggles. Saved preference is not activation.
   The AI controller owns the guarded transaction and fresh readback. */
(()=>{
  "use strict";
  const dock=document.getElementById("v17DrivingModeDock");if(!dock)return;
  const buttons=[...dock.querySelectorAll("[data-drive-mode]")],notice=document.getElementById("v17DrivingModeStatus");
  const names={steering_and_throttle:"AI throttle",steering_manual_throttle:"Manual throttle",steering_only:"Fixed throttle"};
  let observed=null,offline=true,busy=false,errorText="",hasObservation=false;
  // Presentation-only confirmation token; never creates or retains authority.
  let glowEpoch=0,refusalEpoch=0,refusalTimer=null;
  function clearGlow(){for(const button of buttons){button.classList.remove("v17-confirmed-glow");button.classList.remove("v17-confirmed-off");}}
  function cancelGlow(){++glowEpoch;clearGlow();}
  function clearRefusal(){
    ++refusalEpoch;clearTimeout(refusalTimer);refusalTimer=null;
    for(const button of buttons)button.classList.remove("v17-refused-glow");
  }
  function refuse(button){
    clearRefusal();
    button.classList.add("v17-refused-glow");
    refusalTimer=setTimeout(()=>clearRefusal(),2000);
  }
  function cancelFeedback(){cancelGlow();clearRefusal();for(const button of buttons)button.setAttribute("aria-busy","false");}
  for(const event of ["pisd:space-stop","pagehide","blur"])window.addEventListener(event,cancelFeedback);
  document.addEventListener("visibilitychange",()=>{if(document.hidden)cancelFeedback();});
  document.getElementById("aiStopAll")?.addEventListener("click",cancelFeedback);
  function message(s,tone="neutral"){
    if(notice.textContent!==s)notice.textContent=s;notice.dataset.tone=tone;
    // No routine text at any point in a mode selection. The live region
    // is outside the dock from first paint; only exceptional warnings
    // appear in the header, with the existing ordinary refusal policy.
    notice.classList.toggle("v17-visually-hidden",
      tone==="neutral"||tone==="good"||
      (tone==="error"&&s==="Mode or driving readiness not confirmed"));
  }
  function render(){
    const ai=observed?.ai_mode||observed?.ai||{},mode=ai.settings?.output_mode;
    const known=!offline&&typeof ai.running==="boolean"&&typeof ai.drive_output_enabled==="boolean";
    const active=known&&ai.running===true&&ai.drive_output_enabled===true&&Boolean(names[mode]);
    const locked=busy||document.body.dataset.v17AIOutputOpen==="true"||document.body.dataset.v17AIActivationPending==="true"||
      ["locked","pending","failed"].includes(document.body.dataset.pisdV17Transition);
    const emulator=observed?.manual_throttle_admission?.allowed!==false&&observed?.runtime_mode==="emulator"&&observed.hardware_requested===false&&observed.motor?.adapter==="emulator"&&observed.motor.hardware_enabled===false&&observed.motor.hardware_requested===false;
    for(const button of buttons){
      const selected=active&&button.dataset.driveMode===mode;
      button.setAttribute("aria-pressed",String(selected));
      if(!selected)button.classList.remove("v17-confirmed-glow");
      button.disabled=locked||!known||(!selected&&observed?.isolated_actuator_recovery?.journal_blocked===true)||(!selected&&button.dataset.driveMode==="steering_manual_throttle"&&!emulator);
      if(button.dataset.driveMode==="steering_manual_throttle")button.title=emulator?button.getAttribute("aria-label"):(observed?.manual_throttle_admission?.reason||"Manual throttle is emulator-only until qualified.");
    }
    dock.setAttribute("aria-busy",String(busy));
    if(busy)return;
    if(!hasObservation)message("Checking driving mode…");
    else if(!known)message("AI state unverified · STOP available","warning");
    else if(observed?.isolated_actuator_recovery?.journal_blocked===true)message(observed.isolated_actuator_recovery.journal_reason||"Explicit neutral recovery required.","error");
    else if(observed?.ai_recording_transition?.state==="failed")message(observed.ai_recording_transition.message||"Recording finalisation failed; retry STOP.","error");
    else if(errorText)message(errorText,"error");
    else if(observed?.unified_ai_fault)message(observed.unified_ai_fault+(ai.last_error?" "+ai.last_error:""),"error");
    else if(active)message(names[mode]+" active","good");
    else if(ai.running&&ai.mode==="preview"&&ai.drive_output_enabled===false)message("AI preview only");
    else if(ai.running||ai.drive_output_enabled)message("AI state inconsistent · STOP available","warning");
    else message("AI inactive");
  }
  window.PiSDV17DrivingModes={
    isConfirmed:()=>!offline&&Boolean(names[(observed?.ai_mode||observed?.ai)?.settings?.output_mode]),
    isActive:()=>!offline&&(observed?.ai_mode||observed?.ai)?.drive_output_enabled===true,
    settingsRefused:()=>{errorText="Deactivate AI driving or press STOP before editing AI settings.";render();},
    observe(status,lost){hasObservation=true;observed=status;offline=lost;if(lost||status?.safety?.latched===true||(status?.ai_mode||status?.ai)?.camera_frame_fault_latched===true)cancelFeedback();render();}
  };
  for(const button of buttons)button.addEventListener("animationend",event=>{
    if(event.animationName==="v17-prediction-outward")button.classList.remove("v17-confirmed-glow");
    if(event.animationName==="v17-prediction-inward")button.classList.remove("v17-confirmed-off");
  });
  for(const button of buttons)button.addEventListener("click",async event=>{
    if(!event.isTrusted||button.disabled||busy||!window.PiSDV17UnifiedDrive)return;
    cancelFeedback();
    const stamp=glowEpoch,refusalStamp=refusalEpoch;
    const originalTitle=button.getAttribute("aria-label");
    for(const b of buttons)b.title=b.getAttribute("aria-label")||"";
    let confirmedActivation=false,confirmedOff=false,refused=false;
    busy=true;errorText="";button.setAttribute("aria-busy","true");render();
    try{
      await window.PiSDV17UnifiedDrive.toggle(event,button.dataset.driveMode,(text,tone="neutral")=>{
        if(tone==="error"){errorText=text;confirmedActivation=false;confirmedOff=false;refused=true;}
        // Only the existing post-start backend readback emits this outcome.
        // STOP success, saved preferences and ordinary polls cannot glow.
        if(tone==="good"&&text==="AI driving active")confirmedActivation=true;
        if(tone==="good"&&text==="AI inactive")confirmedOff=true;
        message(text,tone);
      });
    }catch(error){
      confirmedActivation=false;confirmedOff=false;refused=true;
      errorText=String(error?.message||error);
    }finally{
      busy=false;button.setAttribute("aria-busy","false");render();
      if(refused&&refusalStamp===refusalEpoch&&!document.hidden){
        button.title=(originalTitle||"AI driving")+": "+errorText;
        refuse(button);
      }
      if(confirmedActivation&&stamp===glowEpoch&&!errorText&&!document.hidden&&
         button.getAttribute("aria-pressed")==="true"&&!button.disabled&&
         observed?.safety?.latched!==true&&
         !["locked","pending","failed"].includes(document.body.dataset.pisdV17Transition)){
        button.classList.add("v17-confirmed-glow");
      }
      const ai=observed?.ai_mode||observed?.ai;
      if(confirmedOff&&stamp===glowEpoch&&!errorText&&!document.hidden&&!offline&&
         ai?.running===false&&ai.drive_output_enabled===false&&observed?.safety?.latched===false&&
         !["locked","pending","failed"].includes(document.body.dataset.pisdV17Transition)){
        button.classList.add("v17-confirmed-off");
      }
    }
  });
  render();
})();
