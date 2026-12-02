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
  const measurements=[];
  const timing=Object.freeze({particle:2500,breath:4000,wave:5000,trail:.25,pairs:3});
  const pairDelay=index=>-timing.particle*index/timing.pairs;
  const clamp=t=>Math.max(0,Math.min(1,t));
  const pointAt=(a,t)=>{
    const n=clamp(t)*(a.length-1),i=Math.min(a.length-2,Math.floor(n)),f=n-i;
    return {x:a[i].x+(a[i+1].x-a[i].x)*f,y:a[i].y+(a[i+1].y-a[i].y)*f};
  };
  const encode=(a,close=false)=>"M "+a.map(p=>p.x.toFixed(4)+" "+p.y.toFixed(4)).join(" L ")+(close?" Z":"");
  const frame=(offset,d)=>({offset,d:'path("'+d+'")'});
  // Physical edges are emitted as individually clipped M/L segments.
  // Keep separate chains across real gaps, but join consecutive segments.
  function chainsFromSegments(d){
    const matches=[...d.matchAll(/M\s*([-\d.]+)\s+([-\d.]+)\s+L\s*([-\d.]+)\s+([-\d.]+)/g)];
    if(!matches.length||matches.map(m=>m[0]).join("").replace(/\s/g,"")!==d.replace(/\s/g,""))return null;
    const chains=[];
    for(const m of matches){
      const a={x:+m[1],y:+m[2]},b={x:+m[3],y:+m[4]};
      if(Math.hypot(a.x-b.x,a.y-b.y)<=.00001)continue;
      const chain=chains.at(-1);
      if(chain&&Math.hypot(a.x-chain.at(-1).x,a.y-chain.at(-1).y)<=.01)chain.push(b);
      else chains.push([a,b]);
    }
    return chains;
  }
  // Resample each chain by arclength, never interpolate through an
  // invisible gap. Degenerate subpaths use butt caps when fragmented.
  function resampleChain(chain){
    if(chain.length<2)return null;
    const lengths=[0];for(let i=1;i<chain.length;i++)lengths.push(lengths.at(-1)+Math.hypot(chain[i].x-chain[i-1].x,chain[i].y-chain[i-1].y));
    const length=lengths.at(-1);if(length<=.001)return null;
    let k=1;
    const points=Array.from({length:65},(_,i)=>{
      const s=length*i/64;while(k<lengths.length-1&&lengths[k]<s)k++;
      const f=(s-lengths[k-1])/(lengths[k]-lengths[k-1]||1);
      return {x:chain[k-1].x+(chain[k].x-chain[k-1].x)*f,y:chain[k-1].y+(chain[k].y-chain[k-1].y)*f};
    });
    return {points,length};
  }
  function edgeSamples(path,d){
    if(!path||!d)return [];
    const chains=chainsFromSegments(d);
    if(chains)return chains.map(resampleChain).filter(Boolean);
    const points=sampleEdge(path,d);
    if(!points)return [];
    return [{points,length:path.getTotalLength()}];
  }
  function segmentedFrames(chains){
    if(!chains.length)return null;
    const total=chains.reduce((n,c)=>n+c.length,0);
    if(total<=.001)return null;
    return Array.from({length:25},(_,i)=>{
      const offset=i/24,t=(-.12+1.24*offset)*total;let start=0;
      const d=chains.map(chain=>{
        const points=Array.from({length:7},(_,k)=>pointAt(chain.points,(t+total*.16*(k/6-.5)-start)/chain.length));
        start+=chain.length;return encode(points);
      }).join(" ");
      return frame(offset,d);
    });
  }
  // Three synchronized pairs. The same normalized travel progress and phase
  // are used on each edge, even when their projected lengths differ. Each
  // trailing band occupies one quarter of the 25% tail. Separate subpaths
  // preserve clipped gaps, with no visible jump across an invisible section.
  function particleFrames(chains){
    if(!chains.length)return null;
    const total=chains.reduce((n,c)=>n+c.length,0);
    if(total<=.001)return null;
    const span=(a,b)=>{
      let start=0;
      return chains.map(chain=>{
        const points=Array.from({length:5},(_,k)=>pointAt(chain.points,((a+(b-a)*k/4)*total-start)/chain.length));
        start+=chain.length;return encode(points);
      }).join(" ");
    };
    const out={head:[],trails:Array.from({length:4},()=>[])};
    for(let i=0;i<=48;i++){
      const t=i/48,fade=Math.min(1,t/.025,(1-t)/.025);
      out.head.push({...frame(t,span(t-.009,t)),opacity:fade});
      for(let k=0;k<4;k++){
        const near=timing.trail*k/4,far=timing.trail*(k+1)/4;
        const opacity=[.92,.55,.28,.09][k]*Math.min(1,Math.max(0,(t-near)/.025),(1-t)/.025);
        out.trails[k].push({...frame(t,span(t-far,t-near)),opacity});
      }
    }
    return out;
  }
  // When a boundary is clipped, derive the ribbon from the actual visible
  // centerline tangent instead; the exact source polygon clips its width.
  // No guide geometry is added outside the source surface.
  function centerRibbonFrames(chains){
    if(!chains.length)return null;
    const chain=chains.reduce((a,b)=>a.length>=b.length?a:b),points=chain.points;
    const ribbon=(t,w)=>{
      const left=[],right=[];
      for(let i=0;i<7;i++){
        const s=clamp(t+w*(i/6-.5)),p=pointAt(points,s);
        const a=pointAt(points,s-.012),b=pointAt(points,s+.012);
        const dx=b.x-a.x,dy=b.y-a.y,len=Math.hypot(dx,dy)||1;
        // Wide cross-sections are clipped to the real projected surface.
        const nx=-dy/len*150,ny=dx/len*150;
        left.push({x:p.x+nx,y:p.y+ny});right.push({x:p.x-nx,y:p.y-ny});
      }
      return encode([...left,...right.reverse()],true);
    };
    return {wave:Array.from({length:25},(_,i)=>frame(i/24,ribbon(-.12+1.24*i/24,.24))),
      waveCore:Array.from({length:25},(_,i)=>frame(i/24,ribbon(-.12+1.24*i/24,.12)))};
  }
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
    // SVG filters use viewBox units, unlike the non-scaling strokes.
    // Normalize EACH axis to the intended screen-pixel blur; otherwise a
    // 4px blur in a 100-unit camera SVG becomes tens of pixels on desktop.
    const filters=[["ambient",4],["core",.8],["breath",3.5],["wave",6],["wave-core",3]].map(([name,px])=>{
      const filter=create("filter",{id:id+"-blur-"+name,filterUnits:"userSpaceOnUse",primitiveUnits:"userSpaceOnUse",x:-30,y:-30,width:160,height:160,"color-interpolation-filters":"sRGB"},defs);
      return {px,blur:create("feGaussianBlur",{stdDeviation:0},filter)};
    });
    let filterKey="";
    function measure(){
      if(host.hasAttribute("hidden"))return;
      const m=base.getScreenCTM();if(!m)return;
      const sx=Math.hypot(m.a,m.b),sy=Math.hypot(m.c,m.d);
      if(!(sx>0&&sy>0))return;
      const key=sx.toFixed(4)+":"+sy.toFixed(4);if(key===filterKey)return;
      filterKey=key;
      for(const {px,blur} of filters)blur.setAttribute("stdDeviation",(px/sx).toFixed(4)+" "+(px/sy).toFixed(4));
      host.dataset.corridorBlur="screen";
    }
    measurements.push(measure);
    const blur=name=>"url(#"+id+"-blur-"+name+")";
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
      const wave=create("path",{class:"v17-corridor-wave",fill:ink,stroke:"none",filter:blur("wave")},clipped);
      const waveCore=create("path",{class:"v17-corridor-wave-core",fill:ink,stroke:"none",filter:blur("wave-core")},clipped);
      const edgePaths=[];
      for(const side of ["left","right"]){
        const glow=create("path",{class:"v17-corridor-edge-breath",fill:"none",stroke:ink,"data-side":side,filter:blur("breath")},group);
        const particles=[];
        for(let index=0;index<timing.pairs;index++){
          const particle=create("g",{class:"v17-corridor-particle","data-side":side,"data-pair":index},group);
          const trailsGroup=create("g",{filter:blur("core")},particle);
          const trails=Array.from({length:4},(_,band)=>create("path",{class:"v17-corridor-particle-trail",fill:"none",stroke:ink,"data-side":side,"data-band":band,"stroke-width":[5,3.8,2.6,1.5][band]},trailsGroup));
          const ambient=create("path",{class:"v17-corridor-edge-ambient",fill:"none",stroke:ink,"data-side":side,filter:blur("ambient")},particle);
          const core=create("path",{class:"v17-corridor-edge-core",fill:"none",stroke:color==="amber"?"#ffdfae":"#fff7e4","data-side":side,filter:blur("core")},particle);
          particles.push({index,particle,trails,ambient,core});
        }
        edgePaths.push({side,glow,particles});
      }
      layers.push({color,group,wave,waveCore,edgePaths});
    }
    let previousSurface="",previousEdges=["","",""],frames=null,clock=null,motionSignature="";
    const animations=new Map();
    const stopMotion=()=>{
      for(const animation of animations.values())animation.cancel();
      animations.clear();clock=null;
    };
    const bindMotion=(element,keys,delay,duration)=>{
      const existing=animations.get(element);
      if(!keys){existing?.cancel();animations.delete(element);return;}
      if(existing){existing.effect.setKeyframes(keys);return;}
      const animation=element.animate(keys,{duration,iterations:Infinity,delay,easing:"linear"});
      if(clock===null)clock=document.timeline.currentTime;
      if(clock!==null)animation.startTime=clock;
      animations.set(element,animation);
    };
    function syncMotion(color){
      if(!frames||!root.matchMedia("(forced-colors:none) and (prefers-reduced-motion:no-preference)").matches||
         !root.CSS?.supports("d",'path("M0 0 L1 1")')){stopMotion();return;}
      for(const layer of layers){
        const enabled=color==="dual"||layer.color===color;
        const waveDelay=layer.color==="amber"?-timing.wave/2:0;
        bindMotion(layer.wave,enabled?frames.wave:null,waveDelay,timing.wave);
        bindMotion(layer.waveCore,enabled?frames.waveCore:null,waveDelay,timing.wave);
        for(const {side,particles} of layer.edgePaths){
          // In dual mode the paired heads use teal on the left and amber
          // on the right, like the owner-approved preview. Both start
          // together; only the independent waves keep colour phase offset.
          const use=enabled&&(color!=="dual"||layer.color===(side==="left"?"teal":"amber"));
          const keys=use?frames[side]:null;
          for(const {index,particle,ambient,core,trails} of particles){
            const delay=pairDelay(index);
            particle.toggleAttribute("hidden",!keys);
            bindMotion(ambient,keys?.head,delay,timing.particle);
            bindMotion(core,keys?.head,delay,timing.particle);
            trails.forEach((el,k)=>bindMotion(el,keys?.trails[k],delay,timing.particle));
          }
        }
      }
    }
    const set=(el,k,v)=>{v=String(v);if(el.getAttribute(k)!==v)el.setAttribute(k,v);};
    const tone=value=>{if(base.dataset.v17CorridorTone!==value)base.dataset.v17CorridorTone=value;};
    function hide(){
      stopMotion();host.setAttribute("hidden","");host.dataset.corridorState="hidden";host.dataset.corridorTone="unknown";host.dataset.corridorWave="unavailable";tone("unknown");
      // Clear geometry to prevent an old path from reappearing after loss.
      set(outline,"d","");set(pulse,"d","");
      for(const layer of layers)for(const {glow,particles} of layer.edgePaths){
        set(glow,"d","");
        for(const {particle,ambient,core,trails} of particles){
          particle.setAttribute("hidden","");
          for(const edge of [ambient,core,...trails])set(edge,"d","");
        }
      }
      for(const layer of layers){set(layer.wave,"d","");set(layer.waveCore,"d","");}
      previousSurface="";previousEdges=["","",""];frames=null;
    }
    function update({color,forward,visible,opacity,surfaceAlpha}){
      const alpha=finiteAlpha(opacity),fillAlpha=finiteAlpha(surfaceAlpha);
      const surface=parts.surface.getAttribute("d")||"",left=parts.left.getAttribute("d")||"",right=parts.right.getAttribute("d")||"",center=parts.center?.getAttribute("d")||"";
      if(!visible||alpha===0||!surface||!["teal","amber","dual"].includes(color)){hide();return;}
      tone(color);
      host.dataset.corridorTone=color;
      if(!forward){stopMotion();host.setAttribute("hidden","");host.dataset.corridorState="static";host.dataset.corridorWave="unavailable";return;}
      const wasHidden=host.hasAttribute("hidden");
      host.dataset.corridorState="active";
      host.removeAttribute("hidden");
      if(wasHidden)measure();
      host.style.setProperty("--v17-corridor-strength",String(alpha*.5));
      // Preview peak is +.04 at 50% strength. The legacy guide's static
      // fill is unusually faint, so do not scale that increase down twice.
      host.style.setProperty("--v17-corridor-fill-pulse",String(Math.min(alpha*.04,1-fillAlpha)));
      set(pulse,"fill",color==="dual"?"url(#"+id+"-dual)":tones[color]);
      if(surface!==previousSurface){
        set(outline,"d",surface);set(pulse,"d",surface);previousSurface=surface;
      }
      const changed=left!==previousEdges[0]||right!==previousEdges[1]||center!==previousEdges[2];
      if(changed){
        const l=edgeSamples(parts.left,left),r=edgeSamples(parts.right,right),c=edgeSamples(parts.center,center);
        const paired=l.length===1&&r.length===1?curvedFrames(l[0].points,r[0].points):null;
        const ribbon=paired||centerRibbonFrames(c);
        frames={left:particleFrames(l),right:particleFrames(r),wave:ribbon?.wave||null,waveCore:ribbon?.waveCore||null};
        for(const layer of layers)for(const {side,glow,particles} of layer.edgePaths){
          const source=side==="left"?left:right;
          set(glow,"d",source);
          for(const {ambient,core,trails} of particles)for(const edge of [ambient,core,...trails]){
            set(edge,"d",source);
            edge.classList.toggle("v17-fragmented-edge",(side==="left"?l:r).length>1);
          }
        }
        previousEdges=[left,right,center];
        // Base attributes retain the source geometry. Only the decorative
        // painted d is interpolated. Independent readiness prevents a
        // clipped edge from disabling the remaining edge or ribbon.
        for(const layer of layers){
          set(layer.wave,"d",frames.wave?frames.wave[12].d.slice(6,-2):"");
          set(layer.waveCore,"d",frames.waveCore?frames.waveCore[12].d.slice(6,-2):"");
        }
        host.dataset.corridorRibbon=ribbon?(paired?"paired":"center-clipped"):"unavailable";
      }
      const supported=Boolean(root.CSS?.supports("d",'path("M0 0 L1 1")'));
      host.dataset.corridorWave=supported&&frames?.wave?"ready":"unavailable";
      host.dataset.corridorLeft=supported&&frames?.left?"ready":"unavailable";
      host.dataset.corridorRight=supported&&frames?.right?"ready":"unavailable";
      const signature=color+"|"+root.matchMedia("(forced-colors:none) and (prefers-reduced-motion:no-preference)").matches;
      if(changed||signature!==motionSignature||!animations.size){syncMotion(color);motionSignature=signature;}
    }
    return {update,hide};
  }
  root.PiSDV17CorridorLighting={attach,actualTone,curvedFrames,chainsFromSegments,resampleChain,segmentedFrames,centerRibbonFrames,particleFrames,timing,pairDelay,measure:()=>measurements.forEach(f=>f())};
})(typeof window!=="undefined"?window:globalThis);
