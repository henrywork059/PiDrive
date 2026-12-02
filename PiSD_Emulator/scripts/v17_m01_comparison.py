"""M01 matched browser comparison, virtual-only, no drive authorization.

Compare the opt-in shell with the unchanged classic cockpit in the same
emulator run. Preserve timings as observations; do not invent a latency
acceptance threshold or claim physical qualification.
"""
import hashlib
import json
import statistics
import time
from collections import Counter
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import expect


# Locator.evaluate passes the located frame element, not its selector.
GEOMETRY = """f => {
    const i=f.querySelector('img'),o=f.querySelector('.mdrv-drive-overlay');
    const a=i.getBoundingClientRect(),b=o.getBoundingClientRect();
    return {image:[a.x,a.y,a.width,a.height],overlay:[b.x,b.y,b.width,b.height],
        natural:[i.naturalWidth,i.naturalHeight],fit:getComputedStyle(i).objectFit,
        scroll:scrollY,viewport:[innerWidth,innerHeight]};
}"""
ALIGNED = """s => {
    const f=document.querySelector(s),i=f.querySelector('img'),o=f.querySelector('.mdrv-drive-overlay');
    const a=i.getBoundingClientRect(),b=o.getBoundingClientRect();
    return i.naturalWidth===426&&i.naturalHeight===240&&a.height>0
      &&new URL(i.currentSrc||i.src,location.href).pathname==='/video_feed'
      &&getComputedStyle(i).objectFit==='contain'
      &&Math.abs(a.width/a.height-i.naturalWidth/i.naturalHeight)<.03
      &&['x','y','width','height'].every(k=>Math.abs(a[k]-b[k])<=2);
}"""


def capture_v17_comparison(browser, runtime, origin, output, revision):
    output=Path(output)
    output.mkdir(parents=True,exist_ok=True)
    report={"revision":revision,"scope":"matched same-run virtual browser comparison; no latency threshold",
            "hardware_enabled":False,"polling_period_ms":{"GET /api/camera/fps-stats":850,
                "GET /api/status":1400,"GET /api/ai/status":1400},
            "comparison_contract":"Match idle status observation counts by function; retain raw endpoint counts and timestamps. Unified replaces separate manual FPS polling; zero redundant FPS requests required. One-request timer phase tolerance unchanged.",
            "pairs":[]}
    path=output/"v17-m01-comparison.json"

    def save():
        path.write_text(json.dumps(report,indent=2),encoding="utf-8")

    def neutral():
        state=runtime.status()
        assert state["hardware_enabled"] is False and state["running"]
        motor=state["engine"]["motor"]
        assert abs(motor["left_intended"])<.001 and abs(motor["right_intended"])<.001,motor

    def stop_hit(page, stop):
        return page.locator(stop).evaluate("""el=>{
            const r=el.getBoundingClientRect(),x=r.x+r.width/2,y=r.y+r.height/2;
            const hit=document.elementFromPoint(x,y);
            return {rect:[r.x,r.y,r.width,r.height],hit:!!hit&&el.contains(hit),
              viewport:[innerWidth,innerHeight],scroll:scrollY};
        }""")

    def check_stop(page,stop):
        row=stop_hit(page,stop)
        x,y,w,h=row["rect"]
        vw,vh=row["viewport"]
        assert row["hit"] and w>=44 and h>=44 and x>=0 and y>=0 and x+w<=vw+1 and y+h<=vh+1,row
        return row

    def settled_geometry(page, frame):
        # The stage ResizeObserver applies responsive icon padding after
        # viewport changes. Alignment alone can already be true for the
        # previous viewport's padding. Require the current measured values
        # and an unchanged rectangle across three animation-frame samples.
        page.evaluate("delete window.__v17M01GeometrySample")
        page.wait_for_function("""s=>{
            const stage=document.querySelector('#v17CameraStage');
            const f=document.querySelector(s);
            const i=f.querySelector('img'),o=f.querySelector('.mdrv-drive-overlay');
            const style=getComputedStyle(stage);
            const w=stage.clientWidth,h=Math.max(0,document.documentElement.clientHeight-Math.ceil(document.querySelector('.v17-topbar').getBoundingClientRect().height));
            const vw=document.documentElement.clientWidth,vh=document.documentElement.clientHeight;
            const clamp=v=>Math.max(0,Math.min(1,v));
            const ratio=.14+.04*Math.max(clamp((1280-vw)/256),clamp((650-vh)/170));
            const preferred=Math.max(44,Math.round(Math.min(w,h)*ratio));
            const size=parseFloat(style.getPropertyValue('--v17-icon-size'));
            const gap=Math.max(6,Math.round(size*.18));
            const buttons=[...stage.querySelectorAll('#v17DrivingModeDock button,#v17CorridorControls > button,#v17UnifiedCaptureDock .v17-capture-button')];
            const realized=buttons.every(el=>{const r=el.getBoundingClientRect();return Math.abs(r.width-size)<=1&&Math.abs(r.height-size)<=1&&getComputedStyle(el).transform==='none'});
            const profile=ratio>=.1799?'compact':ratio<=.1401?'large':'transition';
            const a=i.getBoundingClientRect(),b=o.getBoundingClientRect();
            const keys=['x','y','width','height'];
            const ready=size>=44&&size<=preferred&&realized
                &&parseFloat(style.getPropertyValue('--v17-icon-gap'))===gap
                &&stage.dataset.v17SizingProfile===profile
                &&['aligned','stacked','flow'].includes(stage.dataset.v17ControlLayout)
                &&keys.every(k=>Math.abs(a[k]-b[k])<=2)
                &&a.height>0&&scrollY===0;
            if(!ready){delete window.__v17M01GeometrySample;return false;}
            const value=JSON.stringify([w,h,size,gap,...keys.map(k=>a[k]),...keys.map(k=>b[k])]);
            const previous=window.__v17M01GeometrySample;
            const count=previous?.value===value?previous.count+1:1;
            window.__v17M01GeometrySample={value,count};
            return count>=3;
        }""",arg=frame,timeout=15000,polling="raf")
        return page.locator(frame).evaluate(GEOMETRY)

    def measure(mode, viewport, variant, sample, pair):
        classic=variant=="classic"
        route="/manual-drive" if mode=="manual" else "/ai-mode"
        shell="#manualDriveShell" if mode=="manual" else "#aiModeShell"
        arm="#mdrvArm" if mode=="manual" else "#aiEnableMotor"
        live="#mdrvLiveCamera" if mode=="manual" else "#aiLive"
        frame="#mdrvPreviewFrame" if mode=="manual" else "#aiPreviewFrame"
        stop="#mdrvStopTop" if mode=="manual" else "#aiStopAll"
        if not classic:
            arm,live,frame,stop="#aiEnableMotor","#aiLive","#aiPreviewFrame","#aiStopAll"
        context=browser.new_context(viewport={"width":viewport[0],"height":viewport[1]})
        row={"variant":variant,"sample":sample,"errors":[]}
        pair["samples"].append(row)
        events=[]
        try:
            page=context.new_page()
            page.bring_to_front()
            base=urlsplit(origin)
            def observe(request):
                u=urlsplit(request.url)
                if (u.scheme,u.netloc)==(base.scheme,base.netloc) and (u.path.startswith("/api/") or u.path=="/video_feed"):
                    events.append((time.monotonic(),request.method,u.path))
            page.on("request",observe)
            page.on("pageerror",lambda exc:row["errors"].append(str(exc)))
            neutral()
            started=time.monotonic()
            page.goto(origin+(route if classic else "/drive?mode="+mode),wait_until="domcontentloaded")
            if classic:
                expect(page.locator(shell)).to_be_visible()
            else:
                expect(page.locator("body")).to_have_attribute("data-pisd-v17-ready","true")
                expect(page.locator("#v17CameraStage")).to_be_visible()
                expect(page.locator(frame)).to_be_visible()
                expect(page.locator("body")).to_have_attribute("data-v17-unified","true")
                expect(page.locator(arm)).to_be_hidden()
                expect(page.locator("#v17DrivingModeDock [aria-pressed='true']")).to_have_count(0)
                ai=runtime._app.config["pisd_services"]["ai_drive"].status()
                assert not ai["running"] and not ai["drive_output_enabled"]
                neutral()
            if classic:expect(page.locator(arm)).not_to_be_checked()
            row["navigation_to_shell_ms"]=(time.monotonic()-started)*1000
            action=time.monotonic() if classic else started
            if classic and page.locator(frame).get_attribute("data-preview-mode")!="live":
                page.locator(live).click()
                expect(page.locator(frame)).to_have_attribute("data-preview-mode","live",timeout=15000)
                row["start_live_to_mode_ms"]=(time.monotonic()-action)*1000
            else:
                if not classic:
                    expect(page.locator(live)).to_have_count(0)
                    expect(page.locator(frame)).to_have_attribute("data-preview-mode","live",timeout=15000)
                row["start_live_to_mode_ms"]=None
            row["live_action_origin"]="button" if classic else "navigation"
            decode=time.monotonic()
            page.wait_for_function("""s=>{const i=document.querySelector(s+' img');return i&&
                i.naturalWidth===426&&i.naturalHeight===240&&
                new URL(i.currentSrc||i.src,location.href).pathname==='/video_feed';}""",arg=frame,timeout=15000)
            row["live_decode_wait_ms"]=(time.monotonic()-decode)*1000
            row["live_action_to_decode_ms"]=(time.monotonic()-action)*1000
            if classic:
                toggle=time.monotonic()
                page.locator("#drivingCockpitToggle").click()
                expect(page.locator("#drivingCockpitToggle")).to_have_attribute("aria-pressed","true")
                page.wait_for_function(ALIGNED,arg=frame,timeout=15000)
                row["classic_toggle_to_aligned_ms"]=(time.monotonic()-toggle)*1000
            else:
                page.wait_for_function(ALIGNED,arg=frame,timeout=15000)
            row["navigation_to_aligned_live_ms"]=(time.monotonic()-started)*1000
            # Measure the initial viewport, not an auto-scroll position.
            page.evaluate("window.scrollTo(0,0)")
            page.wait_for_function("scrollY===0")
            row["geometry"]=page.locator(frame).evaluate(GEOMETRY)
            # Measure the same positively neutral unarmed state as Classic.
            # Unified may initially hold emulator-only neutral authority;
            # use the actual STOP action after navigation timing is recorded.
            if not classic:
                page.locator(stop).click()
                expect(page.locator("body")).to_have_attribute("data-pisd-v17-transition","confirmed")
                expect(page.locator(arm)).not_to_be_checked()
                neutral()
            # One long window per variant/pair, with per-request timestamps.
            # A one-request endpoint-count difference is the timer phase
            # envelope, not a new performance threshold. Keep actual counts.
            if sample==0:
                page.wait_for_timeout(2000)
                offset=len(events)
                begin=time.monotonic()
                page.wait_for_timeout(17000)
                elapsed=time.monotonic()-begin
                quiet=events[offset:]
                allowed={"GET /api/camera/fps-stats","GET /api/status"} if classic and mode=="manual" else {"GET /api/ai/status"}
                labels=[m+" "+p for _,m,p in quiet]
                assert set(labels)==allowed,labels
                row["quiet_window_ms"]=elapsed*1000
                row["quiet_counts"]=dict(Counter(labels))
                row["quiet_timestamps_ms"]={k:[round((t-begin)*1000,3) for t,m,p in quiet if m+" "+p==k] for k in sorted(allowed)}
                row["quiet_interval_median_ms"]={k:statistics.median([v-u for u,v in zip(ts,ts[1:])]) for k,ts in row["quiet_timestamps_ms"].items()}
            if not classic and sample==0:
                # The unified cockpit replaced the two mode links with
                # actual Settings / AI settings / STOP header controls.
                nav=page.get_by_role("navigation",name="Cockpit actions")
                expect(page.locator("#v17ModeNav")).to_be_hidden()
                links=[nav.get_by_role("link",name="Settings",exact=True),nav.get_by_role("button",name="AI settings",exact=True),nav.get_by_role("button",name="STOP",exact=True)]
                links[0].focus()
                page.keyboard.press("Shift+Tab")
                page.keyboard.press("Tab")
                focus=[]
                for idx,link in enumerate(links):
                    if idx: page.keyboard.press("Tab")
                    expect(link).to_be_focused()
                    info=link.evaluate("""el=>{const r=el.getBoundingClientRect(),s=getComputedStyle(el);
                        return {name:el.textContent.trim(),focusVisible:el.matches(':focus-visible'),
                          outline:s.outlineStyle,outlineWidth:parseFloat(s.outlineWidth),
                          rect:[r.x,r.y,r.width,r.height],current:el.getAttribute('aria-current'),
                          transform:s.transform,buttonScale:getComputedStyle(document.documentElement).getPropertyValue('--pisd-ui-button-scale')};}""")
                    assert info["focusVisible"] and info["outline"]!="none" and info["outlineWidth"]>=2,info
                    assert info["rect"][2]>=44 and info["rect"][3]>=44,info
                    assert info["transform"]=="none",info
                    focus.append(info)
                row["navigation_keyboard"]=focus
                page.evaluate("document.activeElement?.blur();window.scrollTo(0,document.documentElement.scrollHeight)")
                page.wait_for_function("scrollY===0")
                assert page.evaluate("document.documentElement.scrollHeight <= innerHeight + 1"), "V17 viewport unexpectedly scrolls"
                row["stop_no_scroll"]=check_stop(page,stop)
                page.evaluate("window.scrollTo(0,0)")
                row["stop_initial"]=check_stop(page,stop)
                original=settled_geometry(page,frame)
                row["resize_original"]=original
                row["resize"]=[]
                for capture_index,(w,h) in enumerate(((2560,1440),(1920,1080),(1366,768),(768,1024),(1024,768),(800,450),(844,390),(1440,900),tuple(viewport))):
                    page.set_viewport_size({"width":w,"height":h})
                    page.evaluate("window.scrollTo(0,0)")
                    page.wait_for_function(ALIGNED,arg=frame,timeout=15000)
                    page.wait_for_function("""s=>{const r=document.querySelector(s+' img').getBoundingClientRect();
                        return scrollY===0&&r.y>=0&&r.y+r.height<=innerHeight+2&&document.documentElement.scrollWidth<=innerWidth+1;}""",arg=frame,timeout=15000)
                    geometry=settled_geometry(page,frame)
                    controls=page.evaluate("""()=>{
                        const stage=document.querySelector('#v17CameraStage');
                        const style=getComputedStyle(stage),rect=e=>{const r=e.getBoundingClientRect();return [r.x,r.y,r.width,r.height]};
                        const buttons=[...stage.querySelectorAll('#v17DrivingModeDock button,#v17CorridorControls > button,#v17UnifiedCaptureDock .v17-capture-button')];
                        const dock=['#v17CorridorControls','#v17UnifiedCaptureDock','#v17DrivingModeDock','#v17JoystickDock'].map(s=>rect(document.querySelector(s)));
                        const vw=document.documentElement.clientWidth,vh=document.documentElement.clientHeight;
                        const budget=Math.max(0,vh-Math.ceil(document.querySelector('.v17-topbar').getBoundingClientRect().height));
                        const ratio=.14+.04*Math.max(Math.max(0,Math.min(1,(1280-vw)/256)),Math.max(0,Math.min(1,(650-vh)/170)));
                        const preferred=Math.max(44,Math.round(Math.min(stage.clientWidth,budget)*ratio));
                        const headerPreferred=Math.max(44,Math.round(Math.min(vw,vh)*ratio*.62));
                        const hit=el=>{const r=el.getBoundingClientRect(),t=document.elementFromPoint(r.x+r.width/2,r.y+r.height/2);return !!t&&el.contains(t)};
                        return {profile:stage.dataset.v17SizingProfile,layout:stage.dataset.v17ControlLayout,size:parseFloat(style.getPropertyValue('--v17-icon-size')),
                          viewport:[vw,vh],budget,preferred,headerPreferred,joystickPreferred:Math.max(88,Math.round(budget*.45)),
                          stage:rect(stage),dock,buttons:buttons.map(el=>({rect:rect(el),name:el.getAttribute('aria-label')||el.title||el.textContent.trim(),hit:hit(el)}))};
                    }""")
                    expected="compact" if w<=1024 or h<=480 else "large"
                    assert controls["profile"]==expected,controls
                    assert all(x["name"] and min(x["rect"][2:])>=44 and x["hit"] for x in controls["buttons"]),controls
                    # The selected ratio must be realized without an arbitrary
                    # cap on ordinary desktop/phone layouts. Tablet/portrait
                    # reflow can reduce the preferred size for collision safety.
                    if expected=="large" or (w,h) in ((800,450),(844,390)):
                        assert controls["size"]==controls["preferred"],controls
                    assert 44<=controls["size"]<=controls["preferred"],controls
                    joy=controls["dock"][3]
                    assert 88<=joy[2]<=controls["joystickPreferred"]+1 and abs(joy[2]-joy[3])<=1,controls
                    stop_geometry=check_stop(page,stop)
                    assert stop_geometry["rect"][3]>=controls["headerPreferred"]-1,stop_geometry
                    assert stop_geometry["rect"][2]>=max(68,controls["headerPreferred"]*1.875)-1,stop_geometry
                    def overlaps(a,b):
                        return min(a[0]+a[2],b[0]+b[2])>max(a[0],b[0])+1 and min(a[1]+a[3],b[1]+b[3])>max(a[1],b[1])+1
                    assert not any(overlaps(a,b) for idx,a in enumerate(controls["dock"]) for b in controls["dock"][idx+1:]),controls
                    neutral()
                    # The final restoration may repeat an earlier viewport.
                    # Preserve both captures; never overwrite a hashed file.
                    file=output/f"rs09-{mode}-{viewport[0]}-{capture_index:02d}-{w}x{h}.png"
                    assert not file.exists(),f"Duplicate responsive evidence path: {file}"
                    page.screenshot(path=str(file),full_page=True)
                    row["resize"].append({"geometry":geometry,"stop":stop_geometry,"responsive":controls,"file":file.name,"sha256":hashlib.sha256(file.read_bytes()).hexdigest()})
                restored=row["resize"][-1]["geometry"]
                assert max(abs(a-b) for a,b in zip(original["image"],restored["image"]))<=2,(original,restored)
                screenshot=output/f"v17-m01-comparison-{mode}-{viewport[0]}.png"
                page.screenshot(path=str(screenshot))
                row["screenshot"]={"file":screenshot.name,"sha256":hashlib.sha256(screenshot.read_bytes()).hexdigest()}
            row["stream_requests"]=sum(m=="GET" and p=="/video_feed" for _,m,p in events)
            assert row["stream_requests"]==1,row
            neutral()
            expect(page.locator(arm)).not_to_be_checked()
            assert not row["errors"],row["errors"]
        except Exception as exc:
            row["failure"]=str(exc)
            raise
        finally:
            context.close()
            save()
        neutral()

    # Alternate order by sample and viewport to reduce systematic warmup bias.
    for mode in ("manual","ai"):
        for viewport in ((1440,900),(390,844)):
            pair={"mode":mode,"viewport":list(viewport),"samples":[]}
            report["pairs"].append(pair)
            for sample in (0,1):
                order=("classic","v17") if (viewport[0]==1440)==(sample==0) else ("v17","classic")
                for variant in order:
                    measure(mode,viewport,variant,sample,pair)
            first={r["variant"]:r for r in pair["samples"] if r["sample"]==0}
            classic_counts=first["classic"]["quiet_counts"]
            unified_counts=first["v17"]["quiet_counts"]
            classic_status="GET /api/status" if mode=="manual" else "GET /api/ai/status"
            counts={"matched_status_observation":unified_counts["GET /api/ai/status"]-classic_counts[classic_status]}
            pair["quiet_count_delta"]=counts
            pair["raw_endpoint_count_delta"]={k:unified_counts.get(k,0)-classic_counts.get(k,0) for k in sorted(set(classic_counts)|set(unified_counts))}
            assert unified_counts.get("GET /api/camera/fps-stats",0)==0,unified_counts
            assert sum(unified_counts.values())<=sum(classic_counts.values())+1,(classic_counts,unified_counts)
            pair["timing_medians_ms"]={}
            for variant in ("classic","v17"):
                rows=[r for r in pair["samples"] if r["variant"]==variant]
                pair["timing_medians_ms"][variant]={k:statistics.median([r[k] for r in rows]) for k in
                    ("navigation_to_shell_ms","live_action_to_decode_ms","navigation_to_aligned_live_ms")}
            save()
            assert all(abs(delta)<=1 for delta in counts.values()),counts
    return report
