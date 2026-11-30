/* V17 AI output: explicit scoped CAS settings editor; no motor writes. */
(()=>{
  "use strict";
  const $=id=>document.getElementById(id),panel=$("v17AIOutputPanel"),open=$("v17AIOutputOpen");
  if(!panel||!open)return;
  const stage=$("v17CameraStage"),close=$("v17AIOutputClose"),save=$("v17AIOutputSave"),reload=$("v17AIOutputReload"),status=$("v17AIOutputStatus");
  const fields=[...panel.querySelectorAll("[data-output-field]")];
  let confirmed=null,busy=false,uncertain=false,opening=false,neutralConfirmed=false;
  const safetyNote=$("v17AIOutputSafetyNote");
  const baseline=new Map();
  const read=el=>el.type==="checkbox"?el.checked:el.tagName==="SELECT"?el.value:el.value===""?undefined:Number(el.value);
  const draft=()=>Object.fromEntries(fields.filter(el=>JSON.stringify(read(el))!==baseline.get(el.dataset.outputField)).map(el=>["ai_mode."+el.dataset.outputField,read(el)]));
  function message(text,tone="neutral"){status.textContent=text;status.dataset.tone=tone;}
  function render(){
    const locked=busy||uncertain||!confirmed||!neutralConfirmed;
    fields.forEach(el=>el.disabled=locked);
    const mode=$("v17OutputMode").value;
    for(const button of panel.querySelectorAll("[data-output-mode]")){
      button.disabled=locked;button.setAttribute("aria-pressed",String(button.dataset.outputMode===mode));
    }
    for(const row of panel.querySelectorAll(".v17-output-row")){
      row.hidden=Boolean(row.dataset.modeOnly&&row.dataset.modeOnly!==mode||row.dataset.modeExclude===mode);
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
  async function api(path,body){
    const headers=body===undefined?{}:{"Content-Type":"application/json","X-PiSD-Settings-Transaction":"1"};
    const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),10000);
    try{
      const res=await fetch(path,{method:body===undefined?"GET":"POST",headers,body:body===undefined?undefined:JSON.stringify(body),cache:"no-store",signal:controller.signal});
      const data=await res.json();
      if(!res.ok||data.ok===false)throw Object.assign(new Error(data.message||"Backend rejected request"),{payload:data,httpStatus:res.status});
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
  async function load(confirmDiscard=false){
    if(busy||!neutralConfirmed)return;
    if(confirmDiscard&&confirmed&&Object.keys(draft()).length&&!window.confirm("Discard AI output draft and reload saved settings?"))return;
    busy=true;render();message("Loading saved settings…");
    try{adopt(await api("/api/settings?layout=v17"));message("Saved settings loaded.");}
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
    document.body.dataset.v17AIOutputOpen="true";
    stage.inert=true;
    panel.hidden=false;open.setAttribute("aria-expanded","true");
    confirmed=null;baseline.clear();uncertain=false;neutralConfirmed=false;
    render();
    await confirmNeutral();
  }
  function closePanel(){
    if(busy||opening||(neutralConfirmed&&uncertain))return;
    if(confirmed&&Object.keys(draft()).length&&!window.confirm("Discard unsaved AI output changes?"))return;
    panel.hidden=true;stage.inert=false;delete document.body.dataset.v17AIOutputOpen;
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
  open.onclick=showPanel;close.onclick=closePanel;reload.onclick=()=>neutralConfirmed?load(true):confirmNeutral();save.onclick=apply;
  fields.forEach(el=>el.addEventListener("input",()=>{message(Object.keys(draft()).length+" unsaved changes");render();}));
  for(const button of panel.querySelectorAll("[data-output-mode]"))button.onclick=()=>{
    $("v17OutputMode").value=button.dataset.outputMode;
    $("v17OutputMode").dispatchEvent(new Event("input",{bubbles:true}));
  };
  for(const slider of panel.querySelectorAll("[data-output-slider]"))slider.oninput=()=>{
    const el=fields.find(e=>e.dataset.outputField===slider.dataset.outputSlider);
    el.value=slider.value;el.dispatchEvent(new Event("input",{bubbles:true}));
  };
  panel.addEventListener("keydown",e=>{if(e.key==="Escape"){e.preventDefault();closePanel();}});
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
  function paint(v){knob.style.top=(50-v*46)+"%";out.textContent=Math.round(v*100)+"%";}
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
  function update(v){desired=Math.max(-1,Math.min(1,v));paint(desired);void send();}
  function release(){
    pointer=key=null;desired=0;paint(0);clearTimeout(timer);timer=null;
    // Always queue a zero behind any in-flight nonzero request.
    if(eligible&&(inFlight||sent!==0)){releasePending=true;void send();}
  }
  function value(e){const rect=pad.getBoundingClientRect();return 1-2*(e.clientY-rect.top)/Math.max(1,rect.height);}
  pad.addEventListener("pointerdown",e=>{
    if(!e.isTrusted||!eligible||releasePending||inFlight||pointer!==null||key!==null||e.button!==0)return;
    e.preventDefault();pointer=e.pointerId;pad.setPointerCapture(pointer);update(value(e));
  });
  pad.addEventListener("pointermove",e=>{if(e.pointerId===pointer)update(value(e));});
  for(const event of ["pointerup","pointercancel","lostpointercapture"])pad.addEventListener(event,e=>{if(e.pointerId===pointer)release();});
  document.addEventListener("keydown",e=>{
    if(!eligible||releasePending||inFlight||!e.isTrusted||!["ArrowUp","ArrowDown"].includes(e.key)||e.repeat||pointer!==null||key!==null)return;
    if(document.activeElement!==pad&&document.activeElement!==document.body)return;
    e.preventDefault();key=e.key;update(e.key==="ArrowUp"?1:-1);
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

/* Unified cockpit mode shortcuts. They select a persisted configuration,
   never authorize motors or start AI. Same guarded CAS contract as editor. */
(()=>{
  "use strict";
  const dock=document.getElementById("v17DrivingModeDock");if(!dock)return;
  const buttons=[...dock.querySelectorAll("[data-drive-mode]")],notice=document.getElementById("v17DrivingModeStatus");
  const open=document.getElementById("v17AIOutputOpen"),stage=document.getElementById("v17CameraStage");
  let observed=null,offline=true,busy=false,mode=null,uncertain=false;
  const names={steering_and_throttle:"AI throttle",steering_manual_throttle:"Manual throttle",steering_only:"Fixed throttle"};
  function message(s,tone="neutral"){if(notice.textContent!==s)notice.textContent=s;notice.dataset.tone=tone;}
  function render(){
    const panelOpen=document.body.dataset.v17AIOutputOpen==="true";
    const ai=observed?.ai_mode||observed?.ai||{};
    for(const button of buttons){
      const selected=!uncertain&&button.dataset.driveMode===mode;
      button.setAttribute("aria-pressed",String(selected));
      button.disabled=busy||offline||uncertain||panelOpen||document.body.dataset.v17AIActivationPending==="true"||!names[mode]||ai.running===true||ai.drive_output_enabled===true||observed?.motor?.manual_lease_active!==false;
    }
  }
  async function api(path,body){
    const abort=new AbortController(),timer=setTimeout(()=>abort.abort(),10000);
    try{
      const res=await fetch(path,{method:body===undefined?"GET":"POST",cache:"no-store",signal:abort.signal,
        headers:body===undefined?{}:{"Content-Type":"application/json","X-PiSD-Settings-Transaction":"1"},
        body:body===undefined?undefined:JSON.stringify(body)});
      const data=await res.json();if(!res.ok||data.ok!==true)throw Error(data.message||"Request failed");
      return data;
    }finally{clearTimeout(timer);}
  }
  window.PiSDV17DrivingModes={isConfirmed:()=>!busy&&!offline&&!uncertain&&Boolean(names[mode]),observe(status,lost){
    observed=status;offline=lost;
    if(!busy){
      const ai=status?.ai_mode||status?.ai||{},actual=ai.settings?.output_mode;
      if(!lost&&names[actual]){mode=actual;uncertain=false;}
      else uncertain=true;
      if(!uncertain&&notice.dataset.tone!=="error")message(names[mode]);
      if(uncertain)message("Mode unverified","warning");
    }
    render();
  }};
  for(const button of buttons)button.addEventListener("click",async event=>{
    if(!event.isTrusted||button.disabled||busy||button.dataset.driveMode===mode)return;
    const requested=button.dataset.driveMode;
    busy=true;document.body.dataset.v17AIOutputOpen="true";stage.inert=true;open.disabled=true;
    window.PiSDV17ManualPrediction?.stop();render();message("Confirming STOP…");
    try{
      if(!await window.PiSDV17Transition.pause())throw Error("STOP not confirmed");
      const before=await api("/api/settings?layout=v17");
      if(!before.settings?.ai_mode)throw Error("Settings readback missing");
      message("Saving mode…");
      const result=await api("/api/settings/apply",{expected:before.settings,changes:{"ai_mode.output_mode":requested}});
      const verified=await api("/api/settings?layout=v17");
      if(JSON.stringify(result.settings)!==JSON.stringify(verified.settings)||verified.settings.ai_mode?.output_mode!==requested)throw Error("Mode readback differs");
      mode=requested;uncertain=false;message(names[mode]+" selected","good");
    }catch(e){uncertain=true;message("Mode not confirmed: "+e.message,"error");}
    finally{
      // Keep motion inhibited until a fresh status is obtained. A failed
      // neutral transition remains independently locked by the fence.
      try{
        const fresh=await api("/api/ai/status");
        observed=fresh;offline=false;
        const actual=fresh.ai?.settings?.output_mode;
        if(names[actual]){mode=actual;uncertain=false;}
      }catch(_){offline=true;uncertain=true;}
      busy=false;stage.inert=false;delete document.body.dataset.v17AIOutputOpen;open.disabled=false;render();
    }
  });
  render();
})();
