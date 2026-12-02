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
  // Sample only the existing projected edge. Physical V1 emits multiple
  // M/L segments; never bridge a genuinely clipped/disconnected section.
  function sampleEdge(path,d){
    const straight=[...d.matchAll(/M\s*([-\d.]+)\s+([-\d.]+)\s+L\s*([-\d.]+)\s+([-\d.]+)/g)];
    if(straight.length>1&&straight.some((m,i)=>i&&Math.hypot(+m[1]-straight[i-1][3],+m[2]-straight[i-1][4])>.01))return null;
    try{
      const length=path.getTotalLength();if(!Number.isFinite(length)||length<=.001)return null;
      const samples=Array.from({length:65},(_,i)=>path.getPointAtLength(length*i/64));
      return samples.every(p=>Number.isFinite(p.x)&&Number.isFinite(p.y))?samples:null;
    }catch(_){return null;}
  }
  // Fixed topology in every keyframe: browser interpolates the actual
  // curved ribbon without a JS animation loop or a screen-space sweep.
  function curvedFrames(left,right){
    if(!left||!right||left.length<2||right.length<2)return null;
    const clamp=t=>Math.max(0,Math.min(1,t));
    const point=(a,t)=>{
      const n=clamp(t)*(a.length-1),i=Math.min(a.length-2,Math.floor(n)),f=n-i;
      return {x:a[i].x+(a[i+1].x-a[i].x)*f,y:a[i].y+(a[i+1].y-a[i].y)*f};
    };
    const span=(a,t,w)=>Array.from({length:7},(_,i)=>point(a,t+w*(i/6-.5)));
    const encode=(a,close=false)=>"M "+a.map(p=>p.x.toFixed(4)+" "+p.y.toFixed(4)).join(" L ")+(close?" Z":"");
    const ribbon=(t,w)=>encode([...span(left,t,w),...span(right,t,w).reverse()],true);
    const frames={left:[],right:[],wave:[],waveCore:[]};
    for(let i=0;i<=24;i++){
      const offset=i/24,t=-.12+1.24*offset;
      for(const [name,d] of [["left",encode(span(left,t,.16))],["right",encode(span(right,t,.16))],["wave",ribbon(t,.24)],["waveCore",ribbon(t,.12)]])
        frames[name].push({offset,d:'path("'+d+'")'});
    }
    return frames;
  }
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
      const group=create("g",{class:"v17-corridor-channel","data-color":color},host);
      const clipped=create("g",{"clip-path":"url(#"+id+"-clip)"},group);
      const wave=create("path",{class:"v17-corridor-wave",fill:ink,stroke:"none"},clipped);
      const waveCore=create("path",{class:"v17-corridor-wave-core",fill:ink,stroke:"none"},clipped);
      const edgePaths=[];
      for(const side of ["left","right"]){
        const glow=create("path",{class:"v17-corridor-edge-breath",fill:"none",stroke:ink,"data-side":side},group);
        const ambient=create("path",{class:"v17-corridor-edge-ambient",fill:"none",stroke:ink,pathLength:1,"data-side":side},group);
        const core=create("path",{class:"v17-corridor-edge-core",fill:"none",stroke:color==="amber"?"#ffdfae":"#fff7e4",pathLength:1,"data-side":side},group);
        edgePaths.push([side,glow,ambient,core]);
      }
      layers.push({color,group,wave,waveCore,edgePaths});
    }
    let previousSurface="",previousEdges=["",""],frames=null,clock=null,motionSignature="";
    const animations=new Map();
    const stopMotion=()=>{
      for(const animation of animations.values())animation.cancel();
      animations.clear();clock=null;
    };
    const bindMotion=(element,keys,delay)=>{
      const existing=animations.get(element);
      if(existing){existing.effect.setKeyframes(keys);return;}
      const animation=element.animate(keys,{duration:2500,iterations:Infinity,delay,easing:"linear"});
      if(clock===null)clock=document.timeline.currentTime;
      if(clock!==null)animation.startTime=clock;
      animations.set(element,animation);
    };
    function syncMotion(color){
      if(!frames||!root.matchMedia("(forced-colors:none) and (prefers-reduced-motion:no-preference)").matches||
         !root.CSS?.supports("d",'path("M0 0 L1 1")')){stopMotion();return;}
      for(const layer of layers){
        const enabled=color==="dual"||layer.color===color;
        const targets=[layer.wave,layer.waveCore,...layer.edgePaths.flatMap(([side,glow,ambient,core])=>[ambient,core])];
        if(!enabled){for(const target of targets){animations.get(target)?.cancel();animations.delete(target);}continue;}
        const delay=layer.color==="amber"?-1250:0;
        bindMotion(layer.wave,frames.wave,delay);bindMotion(layer.waveCore,frames.waveCore,delay);
        for(const [side,glow,ambient,core] of layer.edgePaths){
          bindMotion(ambient,frames[side],delay);bindMotion(core,frames[side],delay);
        }
      }
    }
    const set=(el,k,v)=>{v=String(v);if(el.getAttribute(k)!==v)el.setAttribute(k,v);};
    const tone=value=>{if(base.dataset.v17CorridorTone!==value)base.dataset.v17CorridorTone=value;};
    function hide(){
      stopMotion();host.setAttribute("hidden","");host.dataset.corridorState="hidden";host.dataset.corridorTone="unknown";host.dataset.corridorWave="unavailable";tone("unknown");
      // Clear geometry to prevent an old path from reappearing after loss.
      set(outline,"d","");set(pulse,"d","");
      for(const layer of layers)for(const [side,...edges] of layer.edgePaths)for(const edge of edges)set(edge,"d","");
      for(const layer of layers){set(layer.wave,"d","");set(layer.waveCore,"d","");}
      previousSurface="";previousEdges=["",""];frames=null;
    }
    function update({color,forward,visible,opacity,surfaceAlpha}){
      const alpha=finiteAlpha(opacity),fillAlpha=finiteAlpha(surfaceAlpha);
      const surface=parts.surface.getAttribute("d")||"",left=parts.left.getAttribute("d")||"",right=parts.right.getAttribute("d")||"";
      if(!visible||alpha===0||!surface||!left||!right||!["teal","amber","dual"].includes(color)){hide();return;}
      tone(color);
      host.dataset.corridorTone=color;
      if(!forward){stopMotion();host.setAttribute("hidden","");host.dataset.corridorState="static";host.dataset.corridorWave="unavailable";return;}
      host.dataset.corridorState="active";
      host.removeAttribute("hidden");
      host.style.setProperty("--v17-corridor-strength",String(alpha*.5));
      // Preview peak is +.04 at 50% strength. The legacy guide's static
      // fill is unusually faint, so do not scale that increase down twice.
      host.style.setProperty("--v17-corridor-fill-pulse",String(Math.min(alpha*.04,1-fillAlpha)));
      set(pulse,"fill",color==="dual"?"url(#"+id+"-dual)":tones[color]);
      if(surface!==previousSurface){
        set(outline,"d",surface);set(pulse,"d",surface);previousSurface=surface;
      }
      const changed=left!==previousEdges[0]||right!==previousEdges[1];
      if(changed){
        for(const layer of layers)for(const [side,...edges] of layer.edgePaths)
          for(const edge of edges)set(edge,"d",side==="left"?left:right);
        previousEdges=[left,right];
        frames=curvedFrames(sampleEdge(parts.left,left),sampleEdge(parts.right,right));
        // d attributes on edge paths preserve the canonical source; WAAPI
        // overrides only the decorative paths' painted geometry.
        if(frames)for(const layer of layers){
          set(layer.wave,"d",frames.wave[12].d.slice(6,-2));
          set(layer.waveCore,"d",frames.waveCore[12].d.slice(6,-2));
        }
      }
      const ready=Boolean(frames&&root.CSS?.supports("d",'path("M0 0 L1 1")'));
      host.dataset.corridorWave=ready?"ready":"unavailable";
      const signature=color+"|"+root.matchMedia("(forced-colors:none) and (prefers-reduced-motion:no-preference)").matches;
      if(changed||signature!==motionSignature||!animations.size){syncMotion(color);motionSignature=signature;}
    }
    return {update,hide};
  }
  root.PiSDV17CorridorLighting={attach,actualTone,curvedFrames};
})(typeof window!=="undefined"?window:globalThis);
