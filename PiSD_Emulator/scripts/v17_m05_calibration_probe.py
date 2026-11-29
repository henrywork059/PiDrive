"""Actual M05 browser: production helper parity and isolated calibration draft."""
import json,hashlib
from pathlib import Path
from copy import deepcopy
from playwright.sync_api import expect

def capture_v17_calibration(browser,runtime,origin,output,revision):
    output=Path(output);ctx=browser.new_context(viewport={"width":1440,"height":900})
    page=ctx.new_page();api=ctx.request;requests=[];errors=[]
    page.on("request",lambda r:requests.append((r.method,r.url.split("?")[0])))
    page.on("pageerror",lambda e:errors.append(str(e)))
    before=api.get(origin+"/api/settings").json()["settings"]
    defaults=api.get(origin+"/api/settings?layout=v17").json()["defaults"]
    report={"revision":revision,"hardware_enabled":False,"checks":[]}
    def neutral():
        s=runtime.status()
        assert s["hardware_enabled"] is False
        assert all(abs(s["engine"]["motor"][k])<.001 for k in ("left_intended","right_intended"))
    def field(key):return page.locator('[data-field="manual_drive.overlay.'+key+'"]')
    def choose(name):page.locator("#v17CalView").select_option(name)
    def test_input(s,t):
        for id,v in (("v17CalSteering",s),("v17CalThrottle",t)):
            page.locator("#"+id).fill(str(v))
    def compare(s,t,profile,settings,motor):
        # The caller repeatedly mutates its draft dictionary. Capture the
        # exact measured inputs once, not references to later draft states.
        settings=deepcopy(settings)
        motor=deepcopy(motor)
        measured_defaults=deepcopy(defaults["manual_drive"]["overlay"] if profile=="manual" else settings)
        actual=page.evaluate("""({s,t,profile,settings,defaults,motor})=>{
            const expected=PiSDOverlayGeometry.roadGuideGeometry({steering:s,throttle:t,settings,defaults,motorSettings:motor});
            const groups=[...document.querySelectorAll('#v17Calibration [data-cal-profile='+profile+']')];
            return {expected,groups:groups.map(g=>({visible:getComputedStyle(g).display!=='none',
                paths:Object.fromEntries([...g.querySelectorAll('[data-part]')].map(p=>[p.dataset.part,p.getAttribute('d')])),
                points:Object.fromEntries([...g.querySelectorAll('[data-point]')].map(p=>[p.dataset.point,[Number(p.getAttribute('cx')),Number(p.getAttribute('cy'))]]))}))};
        }""",{"s":s,"t":t,"profile":profile,"settings":settings,"defaults":measured_defaults,"motor":motor})
        g=actual["expected"]
        for group in actual["groups"]:
            assert group["paths"]=={k:g[k] for k in ("surfacePath","leftPath","rightPath","centerPath")}
            for k in ("start","end"):
                assert all(abs(x-y)<=.0051 for x,y in zip(group["points"][k],[g[k]["x"],g[k]["y"]]))
            assert group["visible"] is (not g["movingReverse"])
        report["checks"].append({"case":"helper_parity","profile":profile,"steering":s,"throttle":t,"end":g["end"],"reverse":g["movingReverse"],"path_sha256":hashlib.sha256(g["centerPath"].encode()).hexdigest(),
                                 "motor":motor,"settings":settings,"defaults":measured_defaults,
                                 "actual_groups":actual["groups"],"steering_mode":g["steeringMode"]})
        return g
    def stop_target():
        result=page.locator("#v17SettingsStop").evaluate("""el=>{const r=el.getBoundingClientRect();const hit=document.elementFromPoint(r.x+r.width/2,r.y+r.height/2);return {rect:[r.x,r.y,r.width,r.height],viewport:[innerWidth,innerHeight],hit:hit===el||el.contains(hit),visible:r.x>=0&&r.y>=0&&r.right<=innerWidth&&r.bottom<=innerHeight};}""")
        assert result["visible"] and result["hit"] and min(result["rect"][2:])>=44,result
        return result
    def shot(name):
        p=output/(name+".png");page.screenshot(path=str(p))
        report["checks"].append({"case":"screenshot","file":p.name,"sha256":hashlib.sha256(p.read_bytes()).hexdigest()})
    try:
        page.goto(origin+"/settings?layout=v17&return=manual",wait_until="domcontentloaded")
        expect(page.locator("#v17SettingsStatus")).to_contain_text("Saved settings loaded")
        page.get_by_role("button",name="Overlays",exact=True).click()
        expect(page.locator("#v17DraftCount")).to_have_text("0 unsaved changes")
        neutral()
        mark=len(requests)
        overlay=deepcopy(before["manual_drive"]["overlay"]);motor=before["motor"]
        field("enabled").check();overlay["enabled"]=True
        choose("both")
        fixed={"path_length_scale":1,"curve_strength":3.35,"opacity":.94,"path_width_scale":.34,"turn_rate_visual_scale":2.2}
        for steering,throttle in ((0,.4),(-.65,.4),(.65,.4),(0,0),(.65,-.4)):
            test_input(steering,throttle)
            compare(steering,throttle,"manual",overlay,motor)
            compare(steering,throttle,"ai",fixed,motor)
        test_input(.55,.4)
        right=compare(.55,.4,"manual",overlay,motor)
        test_input(-.55,.4);left=compare(-.55,.4,"manual",overlay,motor)
        assert left["end"]["x"]<50<right["end"]["x"]
        test_input(.55,.4)
        # All seven slider/numeric pairs must update the actual helper path
        # or rendering opacity immediately, without changing saved settings.
        for key,value in (("turn_rate_visual_scale",3.1),("path_length_scale",1.4),("path_width_scale",.55),("base_y",85),("horizon_y",42),("perspective_scale",85),("opacity",.6)):
            original=overlay[key]
            slider=page.locator('[data-cal-slider="manual_drive.overlay.'+key+'"]')
            slider.fill(str(value));expect(field(key)).to_have_value(str(value))
            overlay[key]=value
            compare(.55,.4,"manual",overlay,motor)
            if key=="opacity":
                alpha=page.locator('#v17CalGuide [data-cal-profile="manual"] [data-part="leftPath"]').evaluate("p=>Number(p.style.opacity)")
                assert abs(alpha-value)<1e-9
            report["checks"].append({"case":"slider_numeric_pair","key":key,"numeric_value":float(field(key).input_value()),"slider_value":float(slider.input_value()),**({"rendered_opacity":alpha} if key=="opacity" else {})})
            field(key).fill(str(original));overlay[key]=original
            compare(.55,.4,"manual",overlay,motor)
        old=float(overlay["turn_rate_visual_scale"]);new=8.25 if old!=8.25 else 8.5
        field("turn_rate_visual_scale").fill(str(new));overlay["turn_rate_visual_scale"]=new
        compare(.55,.4,"manual",overlay,motor);compare(.55,.4,"ai",fixed,motor)
        field("base_y").focus()
        # A horizontal SVG line has a zero-height geometric bbox; verify
        # actual display and coordinates, not HTMLElement visibility heuristics.
        assert page.locator("#v17CalHighlight").evaluate("el=>!el.hasAttribute('hidden')&&getComputedStyle(el).display!=='none'")
        projected=compare(.55,.4,"manual",overlay,motor)
        assert abs(float(page.locator("#v17CalHighlight").get_attribute("y1"))-projected["start"]["y"])<1e-7
        field("enabled").uncheck()
        assert page.locator('#v17CalGuide [data-cal-profile="manual"]').evaluate("g=>getComputedStyle(g).display==='none'")
        field("enabled").check()
        page.locator("#v17CalShow").uncheck()
        assert page.locator('#v17CalGuide [data-cal-profile="ai"]').evaluate("g=>getComputedStyle(g).display==='none'")
        page.locator("#v17CalShow").check()
        assert not [r for r in requests[mark:] if r[0]=="POST"]
        assert api.get(origin+"/api/settings").json()["settings"]==before
        page.locator("#v17CalLive").click()
        expect(page.locator("#v17CalImage")).to_be_visible(timeout=15000)
        for w,h in ((1440,900),(390,844),(1440,900)):
            page.set_viewport_size({"width":w,"height":h})
            rect=page.evaluate("""()=>{const a=document.getElementById('v17CalImage').getBoundingClientRect(),b=document.getElementById('v17CalGuide').getBoundingClientRect();return {delta:Math.max(...['x','y','width','height'].map(k=>Math.abs(a[k]-b[k]))),overflow:document.documentElement.scrollWidth>innerWidth+1,streams:document.querySelectorAll('img[src="/video_feed"]').length}}""")
            assert rect["delta"]<=1 and not rect["overflow"] and rect["streams"]==1,rect
            compare(.55,.4,"manual",overlay,motor)
            report["checks"].append({"case":"image_alignment","size":[w,h],**rect})
            if w==390 or len([x for x in report["checks"] if x["case"]=="image_alignment" and x["size"]==[1440,900]])==1:
                page.locator("#v17CalFrame").scroll_into_view_if_needed()
                report["checks"].append({"case":"stop_hit_target","size":[w,h],**stop_target()})
                shot("v17-m05-calibration-"+str(w))
            if w==390:
                field("opacity").focus()
                page.locator(".v17-calibration-controls").evaluate("el=>el.scrollIntoView({block:'end'})")
                report["checks"].append({"case":"mobile_control_scroll_stop",**stop_target()})
                visible=page.locator("#v17CalFrame").evaluate("""el=>{const r=el.getBoundingClientRect(),h=document.querySelector('.st-topbar').getBoundingClientRect();return {top:r.top,bottom:r.bottom,headerBottom:h.bottom,viewport:innerHeight,visible:r.top>=h.bottom-1&&r.bottom<=innerHeight+1}}""")
                assert visible["visible"],visible
                report["checks"].append({"case":"mobile_control_scroll_preview",**visible})
                shot("v17-m05-mobile-controls")
        page.locator("#v17CalFreeze").click()
        expect(page.locator("#v17CalImage")).to_be_hidden()
        page.locator("#v17Discard").click()
        expect(page.locator("#v17DraftCount")).to_have_text("0 unsaved changes")
        page.locator("#v17Reset").click()
        if page.locator("#v17Discard").is_enabled():page.locator("#v17Discard").click()
        assert api.get(origin+"/api/settings").json()["settings"]==before
        field("turn_rate_visual_scale").fill("")
        page.locator("#v17Apply").click()
        expect(page.locator("#v17SettingsStatus")).to_contain_text("Invalid value")
        assert not [r for r in requests[mark:] if r[0]=="POST"]
        field("turn_rate_visual_scale").fill(str(new))
        with page.expect_request(lambda r:r.method=="POST" and r.url.endswith("/api/settings/apply")) as sent:
            page.locator("#v17Apply").click()
        assert sent.value.post_data_json["changes"]=={"manual_drive.overlay.turn_rate_visual_scale":new}
        expect(page.locator("#v17SettingsStatus")).to_contain_text("Applied and read back")
        after=deepcopy(before);after["manual_drive"]["overlay"]["turn_rate_visual_scale"]=new
        assert api.get(origin+"/api/settings").json()["settings"]==after
        page.reload(wait_until="domcontentloaded")
        expect(page.locator("#v17SettingsStatus")).to_contain_text("Saved settings loaded")
        page.get_by_role("button",name="Overlays",exact=True).click()
        expect(field("turn_rate_visual_scale")).to_have_value(str(new))
        expect(page.locator("#v17DraftCount")).to_have_text("0 unsaved changes")
        expect(page.locator("#v17CalImage")).to_be_hidden()
        neutral();report["checks"].append({"case":"draft_reset_discard_apply_reload","changed_keys":sent.value.post_data_json["changes"],"posts":len([r for r in requests[mark:] if r[0]=="POST"])})
        assert len([r for r in requests[mark:] if r[0]=="POST"])==1
        # Persist a second visibly different alignment value and verify the
        # unmodified production Manual renderer on a fresh page, with zero input.
        base=86 if after["manual_drive"]["overlay"]["base_y"]!=86 else 83
        field("base_y").fill(str(base));page.locator("#v17Apply").click()
        expect(page.locator("#v17SettingsStatus")).to_contain_text("Applied and read back")
        after["manual_drive"]["overlay"]["base_y"]=base
        assert api.get(origin+"/api/settings").json()["settings"]==after
        test_input(0,0)
        projected=compare(0,0,"manual",after["manual_drive"]["overlay"],motor)
        page.goto(origin+"/drive?mode=manual",wait_until="domcontentloaded")
        expect(page.locator("body")).to_have_attribute("data-pisd-v17-ready","true")
        for id,key in (("mdrvOverlaySurface","surfacePath"),("mdrvOverlayPathWide","leftPath"),("mdrvOverlayPathGuide","rightPath"),("mdrvOverlayPath","centerPath")):
            expect(page.locator("#"+id)).to_have_attribute("d",projected[key],timeout=15000)
        neutral()
        # Record one isolated session through the existing Manual controls.
        page.locator("#mdrvRecordToggle").click()
        expect(page.locator("#mdrvRecordingIndicator")).to_have_attribute("data-v17-capture-state","active",timeout=15000)
        state=api.get(origin+"/api/recording/status").json()["recording"]
        sid=state["active_session"]["session_id"]
        page.wait_for_timeout(1100)
        page.locator("#mdrvRecordToggle").click()
        expect(page.locator("#mdrvRecordingIndicator")).to_have_attribute("data-v17-capture-state","off",timeout=15000)
        item=next(x for x in api.get(origin+"/api/recording/items").json()["collections"]["recordings"] if x["id"].endswith(sid))
        raw=api.get(origin+"/api/recording/download.zip",params={"kind":"recording","id":item["id"]})
        assert raw.ok
        import io,zipfile
        from PIL import Image
        target=output/"v17-m05-calibrated-recording.zip";target.write_bytes(raw.body())
        with zipfile.ZipFile(target) as z:
            assert z.testzip() is None
            prefix=next(n for n in z.namelist() if n.endswith("/manifest.json")).rsplit("/",1)[0]
            manifest=json.loads(z.read(prefix+"/manifest.json"))
            metadata=json.loads(z.read(prefix+"/overlay_settings.json"))
            rows=[json.loads(v) for v in z.read(prefix+"/records.jsonl").splitlines()]
            labels=[json.loads(v) for v in z.read(prefix+"/labels.jsonl").splitlines()]
            assert len(rows)==len(labels)==manifest["frame_count"]>0 and not manifest["running"]
            assert metadata["overlay_settings"]==manifest["overlay_settings"]==after["manual_drive"]["overlay"]
            for row,label in zip(rows,labels):
                assert row["overlay_settings"]==label["overlay_settings"]==after["manual_drive"]["overlay"]
                assert row["training_label"]==label and label["steering"]==label["throttle"]==0
                with Image.open(io.BytesIO(z.read(prefix+"/"+label["frame"]))) as im:im.load()
        report["checks"].append({"case":"production_manual_renderer_and_recording_metadata","frames":len(rows),"file":target.name,"sha256":hashlib.sha256(target.read_bytes()).hexdigest(),"overlay":after["manual_drive"]["overlay"]})
        neutral()
        # Switch only the real saved steering-mode preference via the guarded
        # settings transaction, then re-open calibration. No motion commands.
        fallback="arcade_mix" if motor["steering_mode"]!="arcade_mix" else "turn_rate"
        current=api.get(origin+"/api/settings").json()["settings"]
        changed=api.post(origin+"/api/settings/apply",headers={"X-PiSD-Settings-Transaction":"1"},data={"expected":current,"changes":{"motor.steering_mode":fallback}})
        assert changed.ok,changed.text()
        current=api.get(origin+"/api/settings").json()["settings"]
        assert current["motor"]["steering_mode"]==fallback
        page.goto(origin+"/settings?layout=v17&return=manual",wait_until="domcontentloaded")
        expect(page.locator("#v17SettingsStatus")).to_contain_text("Saved settings loaded")
        page.get_by_role("button",name="Overlays",exact=True).click();choose("both")
        for steering,t in ((-.35,.4),(0,0),(.35,.4),(.35,-.4)):
            test_input(steering,t)
            for profile,settings in (("manual",current["manual_drive"]["overlay"]),("ai",fixed)):
                g=compare(steering,t,profile,settings,current["motor"])
                assert g["steeringMode"]==fallback
        report["checks"].append({"case":"real_saved_motor_mode_fallback","mode":fallback})
        # Replay the serialized measurements against the production helper
        # after all draft edits. This catches stale/mutable evidence inputs
        # even when each original in-browser comparison passed.
        serialized=json.loads(json.dumps([c for c in report["checks"] if c["case"]=="helper_parity"],allow_nan=False))
        replay=page.evaluate("""cases=>cases.map(c=>{
            const g=PiSDOverlayGeometry.roadGuideGeometry({steering:c.steering,throttle:c.throttle,settings:c.settings,defaults:c.defaults,motorSettings:c.motor});
            return {center:g.centerPath,end:g.end,mode:g.steeringMode,reverse:g.movingReverse,
                groups:c.actual_groups.map(a=>({
                    paths:['leftPath','rightPath','centerPath','surfacePath'].every(k=>a.paths[k]===g[k]),
                    points:['start','end'].every(k=>Math.abs(a.points[k][0]-g[k].x)<=.0051&&Math.abs(a.points[k][1]-g[k].y)<=.0051),
                    visibility:a.visible===!g.movingReverse}))};
        })""",serialized)
        assert len(serialized)==len(replay)==41
        for c,r in zip(serialized,replay):
            assert hashlib.sha256(r["center"].encode()).hexdigest()==c["path_sha256"],c
            assert r["end"]==c["end"] and r["mode"]==c["steering_mode"] and r["reverse"]==c["reverse"],c
            assert len(r["groups"])==2 and all(all(g.values()) for g in r["groups"]),c
        report["checks"].append({"case":"serialized_geometry_replay","cases":len(replay),"passed":len(replay)})
        neutral();assert not errors,errors
    finally:
        if api.get(origin+"/api/recording/status").json()["recording"].get("active_session"):
            api.post(origin+"/api/recording/stop",data={})
        current=api.get(origin+"/api/settings").json()["settings"]
        changes={"manual_drive.overlay."+k:v for k,v in before["manual_drive"]["overlay"].items() if current["manual_drive"]["overlay"].get(k)!=v}
        if current["motor"]["steering_mode"]!=before["motor"]["steering_mode"]:
            changes["motor.steering_mode"]=before["motor"]["steering_mode"]
        if changes:
            r=api.post(origin+"/api/settings/apply",headers={"X-PiSD-Settings-Transaction":"1"},data={"expected":current,"changes":changes})
            assert r.ok,r.text()
        restored=api.get(origin+"/api/settings").json()["settings"]
        assert restored==before
        def config_digest(value):
            return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()
        report["configuration_roundtrip"]={"before_sha256":config_digest(before),"restored_sha256":config_digest(restored)}
        neutral();ctx.close()
        report["original_settings_restored"]=True;report["page_errors"]=errors
        (output/"v17-m05-calibration.json").write_text(json.dumps(report,indent=2))
