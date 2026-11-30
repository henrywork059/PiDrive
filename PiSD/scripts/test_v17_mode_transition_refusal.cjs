"use strict";
const assert=require("node:assert/strict"),fs=require("node:fs"),path=require("node:path");
const source=fs.readFileSync(path.join(__dirname,"../pisd/web/static/js/v17_ai_output.js"),"utf8");
const start=source.lastIndexOf("(()=>{");
assert.ok(start>=0);
const code=source.slice(start);
function fixture(){
  function element(mode){
    const attrs={"aria-label":mode||""},handlers={},classes=new Set();
    return {attrs,handlers,classes,dataset:{driveMode:mode},disabled:false,title:"",
      classList:{add:k=>classes.add(k),remove:k=>classes.delete(k),toggle:(k,on)=>on?classes.add(k):classes.delete(k)},
      setAttribute:(k,v)=>attrs[k]=String(v),getAttribute:k=>attrs[k],
      addEventListener:(k,v)=>handlers[k]=v};
  }
  const buttons=["steering_and_throttle","steering_manual_throttle","steering_only"].map(element);
  const dock=element(),notice=element(),stop=element();
  dock.querySelectorAll=()=>buttons;
  const document={body:{dataset:{}},hidden:false,getElementById:id=>({v17DrivingModeDock:dock,v17DrivingModeStatus:notice,aiStopAll:stop})[id],addEventListener(){}};
  let toggles=0;
  const window={addEventListener(){},PiSDV17UnifiedDrive:{toggle:async()=>{toggles++;}}};
  new Function("window","document","setTimeout","clearTimeout",code)(window,document,()=>1,()=>{});
  const state={runtime_mode:"emulator",hardware_requested:false,motor:{adapter:"emulator",hardware_requested:false,hardware_enabled:false},safety:{latched:false},ai_mode:{running:false,drive_output_enabled:false,settings:{output_mode:"steering_and_throttle"}}};
  const observe=()=>window.PiSDV17DrivingModes.observe(state,false);
  return {document,buttons,observe,toggles:()=>toggles};
}
(async()=>{
const f=fixture();
for(const state of ["locked","pending","failed"]){
  f.document.body.dataset.pisdV17Transition=state;f.observe();
  for(const button of f.buttons){
    assert.equal(button.disabled,true);
    await button.handlers.click({isTrusted:true});
    assert.equal(button.attrs["aria-pressed"],"false");
  }
  assert.equal(f.toggles(),0);
}
f.document.body.dataset.pisdV17Transition="confirmed";f.observe();
assert.ok(f.buttons.every(b=>!b.disabled));
await f.buttons[0].handlers.click({isTrusted:true});
assert.equal(f.toggles(),1);
console.log("V17 mode buttons require confirmed STOP recovery");
})().catch(error=>{console.error(error);process.exitCode=1;});
