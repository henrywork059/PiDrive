/* V17-only confirmed drafts, no polling or edit-triggered mutations. */
(() => {
  "use strict";
  const $=id=>document.getElementById(id);
  const inputs=[...document.querySelectorAll("[data-field]")];
  const fields=Object.fromEntries(inputs.map(e=>[e.dataset.field,e]));
  const get=(obj,path)=>path.split(".").reduce((v,k)=>v?.[k],obj);
  let confirmed=null, defaults=null, category="AI Model", busy=false, uncertain=false, lastResponse=null;
  let allowStopNavigation=false;
  // A loaded legacy value can be represented differently in a DOM control
  // (missing/null, string boolean, numeric text). Never submit such a value
  // merely because the control rendered it. Keep raw confirmed JSON for CAS.
  const renderedBaseline=new Map();
  const status=(message,tone="neutral")=>{
    const el=$("v17SettingsStatus");
    el.textContent=message;el.dataset.tone=tone;
  };
  const categoryOf=el=>el.closest("[data-settings-category]")?.dataset.settingsCategory;
  let saveTimer=null;
  function clearSaveEffect(){
    clearTimeout(saveTimer);saveTimer=null;delete $("v17Apply").dataset.saved;
  }
  function saveEffect(){
    clearSaveEffect();$("v17Apply").dataset.saved="true";
    saveTimer=setTimeout(clearSaveEffect,500);
  }
  function read(el) {
    if(el.dataset.kind==="bool")return el.checked;
    if(el.dataset.kind==="crop"){try{return JSON.parse(el.value);}catch{return undefined;}}
    if(el.dataset.kind==="choice"){try{return JSON.parse(el.value);}catch{return undefined;}}
    return el.value===""?undefined:Number(el.value);
  }
  function fill(el,value){
    if(el.dataset.kind==="bool")el.checked=value===true||["true","1","yes","on"].includes(String(value).toLowerCase());
    else if(el.dataset.kind==="crop")el.value=JSON.stringify(value??null);
    else if(el.dataset.kind==="choice"){
      const json=JSON.stringify(value);
      if(![...el.options].some(x=>x.value===json) && json!==undefined){
        const option=new Option(String(value)+" (saved)",json);el.add(option);
      }
      el.value=json??"";
    } else el.value=value??"";
  }
  function changes(scope=null){
    if(!confirmed)return {};
    return Object.fromEntries(inputs.filter(e=>(!scope||categoryOf(e)===scope)&&JSON.stringify(read(e))!==renderedBaseline.get(e.dataset.field)).map(e=>[e.dataset.field,read(e)]));
  }
  function render(){
    const count=Object.keys(changes(category)).length, other=Object.keys(changes()).length-count;
    $("v17DraftCount").textContent=(count?count+" unsaved": "No changes")+(other?" · "+other+" in other categories":"");
    const overlayDraft=changes("Overlays"),overlayCount=Object.keys(overlayDraft).length;
    $("v17ParamDirtyCount").textContent=overlayCount?overlayCount+" changed":"";
    for(const el of inputs.filter(e=>categoryOf(e)==="Overlays")){
      const changed=Object.prototype.hasOwnProperty.call(overlayDraft,el.dataset.field);
      const row=el.closest(".v17-parameter-row");if(row)row.dataset.changed=String(changed);
    }
    for(const e of document.querySelectorAll("[data-category]"))e.disabled=busy;
    $("v17Apply").disabled=busy||uncertain||!confirmed||!count;
    $("v17Discard").disabled=busy||!confirmed||!count;
    $("v17Reset").disabled=busy||uncertain||!defaults;
    $("v17Reload").disabled=busy;
    for(const e of inputs)e.disabled=busy||!confirmed||uncertain;
    for(const e of document.querySelectorAll(".v17-service-actions button"))if(e.id!=="v17ExportDiagnostics")e.disabled=busy||uncertain||!confirmed;
    window.PiSDV17Calibration?.update({confirmed,defaults,active:category==="Overlays",locked:busy||uncertain||!confirmed});
  }
  function show(data){lastResponse=data;$("v17SettingsResponse").textContent=JSON.stringify(data,null,2);}
  async function api(path,method="GET",body){
    const headers={};
    if(method==="POST")headers["X-PiSD-Settings-Transaction"]="1";
    if(body!==undefined&&!(body instanceof FormData)){headers["Content-Type"]="application/json";body=JSON.stringify(body);}
    const controller=method==="GET"?new AbortController():null;
    const timer=controller?setTimeout(()=>controller.abort(),5000):null;
    try{
      const r=await fetch(path,{method,body,headers,cache:"no-store",signal:controller?.signal});
      const data=await r.json();show(data);
      if(!r.ok||data.ok===false)throw Object.assign(new Error(data.message||"Backend rejected request"),{payload:data,httpStatus:r.status});
      return data;
    }finally{if(timer!==null)clearTimeout(timer);}
  }
  function adopt(data){
    if(!data.settings||typeof data.settings!=="object")throw Error("Settings readback missing");
    confirmed=data.settings;defaults=data.defaults||defaults;uncertain=false;
    renderedBaseline.clear();
    for(const e of inputs){
      fill(e,get(confirmed,e.dataset.field));
      renderedBaseline.set(e.dataset.field,JSON.stringify(read(e)));
    }
    window.PiSDPanelPresentation?.apply(confirmed.panel_presentation);
  }
  async function load(){
    if(busy)return;
    if(Object.keys(changes()).length&&!window.confirm("Discard draft and reload saved settings?"))return;
    busy=true;render();
    try{adopt(await api("/api/settings?layout=v17"));status("Saved settings loaded.");}
    catch(e){uncertain=true;status("Readback unconfirmed: "+e.message);}
    finally{busy=false;render();}
  }
  async function apply(){
    if(busy||uncertain||!confirmed)return;
    const scope=category, draft=changes(scope);
    // Preserve even invalid raw drafts in other categories across verified
    // readback; only the current category is submitted.
    const otherDrafts=inputs.filter(e=>categoryOf(e)!==scope&&Object.hasOwn(changes(),e.dataset.field))
      .map(e=>({el:e,value:e.value,checked:e.checked}));
    for(const [path,value] of Object.entries(draft)){
      const el=fields[path];
      const validCrop=el.dataset.kind!=="crop"||value===null||
        (Array.isArray(value)&&value.length===4&&value.every(v=>Number.isSafeInteger(v)&&v>=0)&&value[2]>0&&value[3]>0);
      if(value===undefined||!el.checkValidity()||!validCrop||(typeof value==="number"&&!Number.isFinite(value))||
          (el.dataset.kind==="integer"&&!Number.isInteger(value))){
        status("Invalid value: "+(el.labels?.[0]?.textContent.trim()||path),"warning");if(el.closest("details"))el.closest("details").open=true;el.focus();return;
      }
    }
    if(!Object.keys(draft).length)return;
    clearSaveEffect();busy=true;render();status("Saving "+scope+"…");
    try{
      const result=await api("/api/settings/apply","POST",{expected:confirmed,changes:draft});
      if(result.ok!==true)throw Error("Apply acknowledgement missing");
      const verified=await api("/api/settings?layout=v17");
      if(JSON.stringify(result.settings)!==JSON.stringify(verified.settings))throw Error("Saved readback differs");
      adopt(verified);
      for(const {el,value,checked} of otherDrafts){if(el.dataset.kind==="bool")el.checked=checked;else el.value=value;}
      window.PiSDPanelPresentation?.save(confirmed.panel_presentation);
      status(scope+" saved.","good");saveEffect();
    }catch(e){
      // A confirmed rollback retains draft for retry. Ambiguous outcomes require reload.
      uncertain=e.payload?.rollback_confirmed!==true && e.httpStatus!==400;
      status("Save not confirmed: "+e.message+(uncertain?" Reload before retrying.":" Draft retained."),"error");
    }finally{busy=false;render();}
  }
  function selectCategory(name){
    category=name;
    const saveHome=name==="Overlays"?$("v17OverlaySaveHome"):$("v17SaveHome");
    if(saveHome)saveHome.append($("v17SettingsToolbar"));
    $("v17SettingsTitle").textContent=name;
    clearSaveEffect();
    document.querySelectorAll("[data-category]").forEach(e=>e.setAttribute("aria-pressed",String(e.dataset.category===name)));
    document.querySelectorAll("[data-settings-category]").forEach(e=>e.hidden=e.dataset.settingsCategory!==name);
    render();
  }
  const sidebar=$("v17SettingsSidebar"), sidebarToggle=$("v17SidebarToggle");
  let pinned=false, hovered=false, suppressHover=false;
  const showSidebar=()=>{
    const expanded=pinned||(hovered&&!suppressHover);
    sidebar.dataset.expanded=String(expanded);
    sidebarToggle.setAttribute("aria-expanded",String(expanded));
    const label=expanded?"Collapse settings menu":"Expand settings menu";
    sidebarToggle.setAttribute("aria-label",label);sidebarToggle.title=label;
  };
  sidebar.addEventListener("pointerenter",e=>{if(e.pointerType==="mouse"){hovered=true;showSidebar();}});
  sidebar.addEventListener("pointerleave",()=>{hovered=false;suppressHover=false;showSidebar();});
  sidebarToggle.addEventListener("click",()=>{
    if(sidebar.dataset.expanded==="true"){pinned=false;suppressHover=true;}
    else{pinned=true;suppressHover=false;}
    showSidebar();
  });
  sidebar.addEventListener("keydown",e=>{if(e.key==="Escape"){pinned=false;suppressHover=true;showSidebar();sidebarToggle.focus();}});
  document.addEventListener("pointerdown",e=>{if(!sidebar.contains(e.target)){pinned=false;hovered=false;showSidebar();}});
  document.querySelectorAll("[data-category]").forEach(e=>e.addEventListener("click",()=>{
    selectCategory(e.dataset.category);
    if(!hovered){pinned=false;showSidebar();}
  }));
  inputs.forEach(e=>e.addEventListener("input",()=>{clearSaveEffect();if($("v17SettingsStatus").dataset.tone==="good"&&$("v17SettingsStatus").textContent===category+" saved.")status("Unsaved changes");render();}));
  $("v17Apply").onclick=apply;$("v17Reload").onclick=load;
  $("v17Discard").onclick=()=>{if(confirmed&&!busy){inputs.filter(e=>categoryOf(e)===category).forEach(e=>fill(e,get(confirmed,e.dataset.field)));clearSaveEffect();render();status("Changes discarded.");}};
  $("v17Reset").onclick=()=>{if(defaults){document.querySelectorAll("[data-settings-category]").forEach(section=>{
    if(section.dataset.settingsCategory===category)section.querySelectorAll("[data-field]").forEach(e=>fill(e,get(defaults,e.dataset.field)));
  });render();status("Defaults drafted. Save to apply.");}};
  async function action(task,mutation=false,reload=false){
    if(busy||uncertain||!confirmed)return;
    if(mutation&&Object.keys(changes()).length){status("Save or discard the settings draft before service actions.");return;}
    busy=true;render();
    try{
      const result=await task();
      if(reload)adopt(await api("/api/settings?layout=v17"));
      if(result?.saved===false)throw Error("Service action succeeded but selection persistence failed.");
      // The settings reload must not hide the service acknowledgement
      // (model provenance/manifest validation or prediction output).
      if(result)show(result);
      $("v17ResponseDetails").open=true;
      status(result?.message||"Backend response received.");
    }catch(e){if(mutation){uncertain=true;}status("Action not confirmed: "+e.message+(mutation?" Reload before another action.":""));}
    finally{busy=false;render();}
  }
  $("v17SettingsStop").onclick=async()=>{try{const d=await api("/api/control/stop","POST",{});status(window.PiSDV17TransitionFactory.neutralAck(d)?"STOP confirmed; driving remains paused.":"STOP unconfirmed.");}catch(e){status("STOP unconfirmed: "+e.message);}};
  const models=async()=>{
    const d=await api("/api/ai/models"), select=$("v17ModelSelect");
    const previous=select.value||confirmed?.ai_mode?.model_id;
    select.replaceChildren(...(d.models||[]).map(m=>new Option(m.id,m.id)));
    if([...select.options].some(o=>o.value===previous))select.value=previous;
    return d;
  };
  $("v17Models").onclick=()=>action(models);
  $("v17LoadModel").onclick=()=>action(()=>api("/api/ai/load-model","POST",{model_id:$("v17ModelSelect").value}),true,true);
  $("v17Predict").onclick=()=>action(()=>api("/api/ai/predict-once","POST",{}),true);
  $("v17UploadModel").onclick=()=>action(async()=>{
    const file=$("v17ModelFile").files[0];if(!file)throw Error("Choose a model file");
    const body=new FormData();body.append("model",file);
    if($("v17ManifestFile").files[0])body.append("manifest",$("v17ManifestFile").files[0]);
    const result=await api("/api/ai/upload-model","POST",body);await models();return result;
  },true,true);
  $("v17DeleteModel").onclick=async()=>{
    const button=$("v17DeleteModel"),model_id=$("v17ModelSelect").value;
    if(!model_id||!await window.PiDriveDestructive.confirm(button,"Delete model permanently? "+model_id))return;
    try{if($("v17ModelSelect").value!==model_id)throw Error("Model selection changed");await action(async()=>{const result=await api("/api/ai/delete-model","POST",{model_id,confirm:true});await models();return result;},true,true);}
    catch(e){status(e.message);}finally{window.PiDriveDestructive.finish(button);render();}
  };
  for(const [id,path] of Object.entries({v17CameraCapabilities:"/api/camera/capabilities",v17Storage:"/api/recording/status",v17Diagnostics:"/api/status",v17Preflight:"/api/preflight",v17Errors:"/api/errors",v17Events:"/api/recent-events"}))$(id).onclick=()=>action(()=>api(path));
  $("v17CameraStart").onclick=()=>action(()=>api("/api/camera/start","POST",{}),true);
  $("v17CameraStop").onclick=()=>action(()=>api("/api/camera/stop","POST",{}),true);
  $("v17ExportDiagnostics").onclick=()=>{if(!lastResponse)return;const url=URL.createObjectURL(new Blob([JSON.stringify(lastResponse,null,2)],{type:"application/json"}));const a=document.createElement("a");a.href=url;a.download="pisd-settings-response.json";a.click();setTimeout(()=>URL.revokeObjectURL(url),500);};
  const classicNavigationSelector="a[data-v17-stop-transition='classic']";
  const classicNavigationMessage="Use a normal click to confirm STOP before opening this Classic page.";
  const isUnmodifiedPrimaryClick=e=>e.type==="click"&&e.button===0&&!e.metaKey&&!e.ctrlKey&&!e.shiftKey&&!e.altKey;
  function blockAlternativeClassicNavigation(e){
    if(isUnmodifiedPrimaryClick(e))return false;
    e.preventDefault();status(classicNavigationMessage);return true;
  }
  document.querySelectorAll(classicNavigationSelector).forEach(a=>{
    for(const type of ["auxclick","contextmenu","dragstart"])a.addEventListener(type,blockAlternativeClassicNavigation);
  });
  document.querySelectorAll("a[href]").forEach(a=>a.addEventListener("click",async e=>{
    if(a.matches(classicNavigationSelector)&&blockAlternativeClassicNavigation(e))return;
    if(busy){e.preventDefault();status("Wait for the current settings response.");return;}
    const draft=Object.keys(changes()).length>0;
    if(draft){
      if(!window.confirm("Discard unsaved settings and leave?"))e.preventDefault();
      else {inputs.forEach(el=>fill(el,get(confirmed,el.dataset.field)));render();}
    }
    if(e.defaultPrevented||!a.matches("[data-v17-stop-transition='classic']"))return;
    e.preventDefault();
    busy=true;render();status("Waiting for backend STOP acknowledgement before opening Classic.");
    try{
      const stopped=await api("/api/control/stop","POST",{});
      if(!window.PiSDV17TransitionFactory.neutralAck(stopped))throw Error("Backend did not confirm neutral output and idle AI.");
      allowStopNavigation=true;
      status("Neutral output confirmed; opening Classic.");
      window.location.assign(a.href);
    }catch(error){
      allowStopNavigation=false;
      status("Classic transition blocked: "+error.message);
    }finally{busy=false;render();}
  }));
  window.addEventListener("beforeunload",e=>{if(!allowStopNavigation&&(busy||Object.keys(changes()).length)){e.preventDefault();e.returnValue="";}});
  window.addEventListener("pageshow",()=>{allowStopNavigation=false;});
  selectCategory(category);load();
})();
