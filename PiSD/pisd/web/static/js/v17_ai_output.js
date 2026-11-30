/* V17 AI output: explicit scoped CAS settings editor; no motor writes. */
(()=>{
  "use strict";
  const $=id=>document.getElementById(id),panel=$("v17AIOutputPanel"),open=$("v17AIOutputOpen");
  if(!panel||!open)return;
  const stage=$("v17CameraStage"),close=$("v17AIOutputClose"),save=$("v17AIOutputSave"),reload=$("v17AIOutputReload"),status=$("v17AIOutputStatus");
  const fields=[...panel.querySelectorAll("[data-output-field]")];
  let confirmed=null,busy=false,uncertain=false,opening=false;
  const baseline=new Map();
  const read=el=>el.type==="checkbox"?el.checked:el.tagName==="SELECT"?el.value:el.value===""?undefined:Number(el.value);
  const draft=()=>Object.fromEntries(fields.filter(el=>JSON.stringify(read(el))!==baseline.get(el.dataset.outputField)).map(el=>["ai_mode."+el.dataset.outputField,read(el)]));
  function message(text,tone="neutral"){status.textContent=text;status.dataset.tone=tone;}
  function render(){
    const locked=busy||uncertain||!confirmed;
    fields.forEach(el=>el.disabled=locked);
    save.disabled=locked||!Object.keys(draft()).length;
    reload.disabled=busy;close.disabled=busy||uncertain;
    open.disabled=opening||busy;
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
    if(busy)return;
    if(confirmDiscard&&confirmed&&Object.keys(draft()).length&&!window.confirm("Discard AI output draft and reload saved settings?"))return;
    busy=true;render();message("Loading saved settings…");
    try{adopt(await api("/api/settings?layout=v17"));message("Saved settings loaded.");}
    catch(e){uncertain=true;message("Readback unavailable: "+e.message,"error");}
    finally{busy=false;render();}
  }
  async function showPanel(){
    if(opening||busy||!panel.hidden)return;
    opening=true;render();
    document.body.dataset.v17AIOutputOpen="true";
    stage.inert=true;
    try{
      if(!await window.PiSDV17Transition.pause()){
        delete document.body.dataset.v17AIOutputOpen;stage.inert=false;return;
      }
      confirmed=null;baseline.clear();uncertain=false;
      panel.hidden=false;open.setAttribute("aria-expanded","true");
      close.focus();await load();
    }finally{opening=false;render();}
  }
  function closePanel(){
    if(busy||uncertain)return;
    if(confirmed&&Object.keys(draft()).length&&!window.confirm("Discard unsaved AI output changes?"))return;
    panel.hidden=true;stage.inert=false;delete document.body.dataset.v17AIOutputOpen;
    open.setAttribute("aria-expanded","false");open.focus();
  }
  async function apply(){
    if(busy||uncertain||!confirmed)return;
    const changes=draft();
    for(const el of fields){
      if(Object.prototype.hasOwnProperty.call(changes,"ai_mode."+el.dataset.outputField)&&(!el.checkValidity()||read(el)===undefined)){
        message("Invalid value: "+el.labels[0].textContent,"error");el.focus();return;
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
  open.onclick=showPanel;close.onclick=closePanel;reload.onclick=()=>load(true);save.onclick=apply;
  fields.forEach(el=>el.addEventListener("input",()=>{message("Unsaved changes");render();}));
  panel.addEventListener("keydown",e=>{if(e.key==="Escape"){e.preventDefault();closePanel();}});
  document.addEventListener("click",e=>{
    if(panel.hidden&&!opening)return;
    if(e.target.closest("a[href]")){e.preventDefault();e.stopImmediatePropagation();message("Close AI output before switching pages.","warning");}
  },true);
  window.addEventListener("beforeunload",e=>{if(!panel.hidden&&(busy||uncertain||confirmed&&Object.keys(draft()).length)){e.preventDefault();e.returnValue="";}});
  render();
})();
