/* V17-D05: approved A+B+C lighting. Pure presentation, no requests,
 * input handlers, timers, geometry generation or authority mutation.
 * The existing guide renderer supplies the exact paths and visibility. */
(function(root){
  "use strict";
  const NS="http://www.w3.org/2000/svg",tones={teal:"#57ffed",amber:"#ffbd57"};
  const modes=new Set(["steering_and_throttle","steering_manual_throttle","steering_only"]);
  function actualTone(status,command){
    const ai=status?.ai_mode||status?.ai,m=status?.motor;
    if(!m||m.adapter_output_confirmed!==true||m.neutral_unconfirmed!==false||
       m.actuator_fault_latched!==false||m.actuator_lifecycle_fault!==false||
       status?.safety?.latched!==false||ai?.camera_frame_fault_latched!==false)return "unknown";
    if(command?.control_source==="ai"){
      return ai.running===true&&ai.drive_output_enabled===true&&modes.has(ai.settings?.output_mode)
        ?"dual":"unknown";
    }
    if(["manual","manual_assist","stopped"].includes(command?.control_source)&&ai?.drive_output_enabled===false)return "teal";
    return "unknown";
  }
  const finiteAlpha=x=>typeof x==="number"&&Number.isFinite(x)?Math.min(1,Math.max(0,x)):0;
  function attach(base,parts,kind){
    if(!base||!parts?.surface||!parts.left||!parts.right)return null;
    const create=(tag,attributes,parent)=>{
      const el=document.createElementNS(NS,tag);
      for(const [k,v] of Object.entries(attributes))el.setAttribute(k,String(v));
      parent.append(el);return el;
    };
    const host=document.createElementNS(NS,"svg");
    host.setAttribute("class","v17-corridor-lighting");
    host.setAttribute("data-corridor-kind",kind);
    host.setAttribute("viewBox",base.getAttribute("viewBox")||"0 0 100 100");
    host.setAttribute("preserveAspectRatio",base.getAttribute("preserveAspectRatio")||"none");
    host.setAttribute("aria-hidden","true");host.setAttribute("focusable","false");
    host.setAttribute("hidden","");
    base.after(host);
    // Legacy actual SVG is in the original inset road container; all
    // physical/raw/prediction siblings share the registered image box.
    if(kind==="legacy")host.classList.add("v17-corridor-lighting-legacy");
    const id="v17-corridor-"+kind,defs=create("defs",{},host);
    const clip=create("clipPath",{id:id+"-clip",clipPathUnits:"userSpaceOnUse"},defs);
    const outline=create("path",{},clip);
    for(const [name,alpha] of [["dual",1],["dual-fill",kind==="legacy"?.1:1]]){
      const gradient=create("linearGradient",{id:id+"-"+name,x1:0,y1:0,x2:100,y2:0,gradientUnits:"userSpaceOnUse"},defs);
      create("stop",{offset:0,"stop-color":tones.teal,"stop-opacity":alpha},gradient);
      create("stop",{offset:1,"stop-color":tones.amber,"stop-opacity":alpha},gradient);
    }
    base.style.setProperty("--v17-corridor-dual-stroke","url(#"+id+"-dual)");
    base.style.setProperty("--v17-corridor-dual-fill","url(#"+id+"-dual-fill)");
    const pulse=create("path",{class:"v17-corridor-surface-pulse",fill:tones.teal,stroke:"none"},host);
    const layers=[];
    for(const [color,ink] of Object.entries(tones)){
      const gradient=create("linearGradient",{id:id+"-wave-"+color,x1:0,y1:0,x2:0,y2:1},defs);
      for(const [offset,alpha] of [[0,0],[.5,.55],[1,0]])create("stop",{offset,"stop-color":ink,"stop-opacity":alpha},gradient);
      const group=create("g",{class:"v17-corridor-channel","data-color":color},host);
      const clipped=create("g",{"clip-path":"url(#"+id+"-clip)"},group);
      const wave=create("rect",{class:"v17-corridor-wave",x:0,width:100,y:0,height:0,fill:"url(#"+id+"-wave-"+color+")"},clipped);
      const edgePaths=[];
      for(const side of ["left","right"]){
        const glow=create("path",{class:"v17-corridor-edge-breath",fill:"none",stroke:ink,"data-side":side},group);
        const ambient=create("path",{class:"v17-corridor-edge-ambient",fill:"none",stroke:ink,pathLength:1,"data-side":side},group);
        const core=create("path",{class:"v17-corridor-edge-core",fill:"none",stroke:color==="amber"?"#ffdfae":"#fff7e4",pathLength:1,"data-side":side},group);
        edgePaths.push([side,glow,ambient,core]);
      }
      layers.push({group,wave,edgePaths});
    }
    let previousSurface="",previousEdges=["",""],waveReady=false;
    const set=(el,k,v)=>{v=String(v);if(el.getAttribute(k)!==v)el.setAttribute(k,v);};
    const tone=value=>{if(base.dataset.v17CorridorTone!==value)base.dataset.v17CorridorTone=value;};
    function hide(){
      host.setAttribute("hidden","");host.dataset.corridorState="hidden";tone("unknown");
      // Clear geometry to prevent an old path from reappearing after loss.
      set(outline,"d","");set(pulse,"d","");
      for(const layer of layers)for(const [side,...edges] of layer.edgePaths)for(const edge of edges)set(edge,"d","");
      previousSurface="";previousEdges=["",""];waveReady=false;
    }
    function update({color,forward,visible,opacity,surfaceAlpha}){
      const alpha=finiteAlpha(opacity),fillAlpha=finiteAlpha(surfaceAlpha);
      const surface=parts.surface.getAttribute("d")||"",left=parts.left.getAttribute("d")||"",right=parts.right.getAttribute("d")||"";
      if(!visible||alpha===0||!surface||!left||!right||!["teal","amber","dual"].includes(color)){hide();return;}
      tone(color);
      host.dataset.corridorTone=color;
      if(!forward){host.setAttribute("hidden","");host.dataset.corridorState="static";return;}
      host.dataset.corridorState="active";
      host.removeAttribute("hidden");
      host.style.setProperty("--v17-corridor-strength",String(alpha*.5));
      host.style.setProperty("--v17-corridor-fill-pulse",String(fillAlpha*(.04/.18)));
      set(pulse,"fill",color==="dual"?"url(#"+id+"-dual)":tones[color]);
      if(surface!==previousSurface){
        set(outline,"d",surface);set(pulse,"d",surface);previousSurface=surface;
        // Bounds are derived from the existing polygon, not an invented
        // trajectory. Read only when geometry changes, never per animation frame.
        let box;try{box=parts.surface.getBBox();}catch(_){}
        waveReady=Boolean(box&&Number.isFinite(box.y)&&Number.isFinite(box.height)&&box.height>0);
        if(waveReady){
          const band=box.height*(46/215);
          host.style.setProperty("--v17-wave-near",box.y+box.height+"px");
          host.style.setProperty("--v17-wave-far",box.y+"px");
          for(const layer of layers){set(layer.wave,"y",-band/2);set(layer.wave,"height",band);}
        }
      }
      host.dataset.corridorWave=waveReady?"ready":"unavailable";
      if(left!==previousEdges[0]||right!==previousEdges[1]){
        for(const layer of layers)for(const [side,...edges] of layer.edgePaths)
          for(const edge of edges)set(edge,"d",side==="left"?left:right);
        previousEdges=[left,right];
      }
    }
    return {update,hide};
  }
  root.PiSDV17CorridorLighting={attach,actualTone};
})(typeof window!=="undefined"?window:globalThis);
