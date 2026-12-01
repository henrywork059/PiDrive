"""M05 retained Classic legacy renderer and calibration compatibility.

The owner removed the split V17 legacy calibration workspace. Its 41
original input cases now exercise the actual retained Classic renderers
with explicitly injected read-only presentation samples, while real
camera, calibration save/readback, recording and ZIP workflows remain
unmocked. The fixture never grants motor authority or sends a drive
command. Physical V1 workspace/mobile preview qualification is M06.
"""
import hashlib
import io
import json
import zipfile
from pathlib import Path
from copy import deepcopy

from PIL import Image
from playwright.sync_api import expect

def capture_v17_calibration(browser,runtime,origin,output,revision):
    output=Path(output);ctx=browser.new_context(viewport={"width":1440,"height":900})
    # Observe the actual browser save response without issuing a second
    # mutation or depending on an unbounded Playwright Response.body().
    ctx.add_init_script("""(()=>{
      const original=window.fetch;
      window.__m05SaveResponses=[];
      window.fetch=async function(input,options){
        const url=new URL(typeof input==='string'?input:input.url,location.href);
        const method=(options?.method||(typeof input==='object'?input.method:null)||'GET').toUpperCase();
        const response=await original.apply(this,arguments);
        if(url.origin===location.origin&&url.pathname==='/api/settings'&&method==='POST'){
          const result={status:response.status,done:false};
          window.__m05SaveResponses.push(result);
          response.clone().json().then(body=>{result.body=body;result.done=true;},
            error=>{result.error=String(error);result.done=true;});
        }
        return response;
      };
    })()""")
    page=ctx.new_page();api=ctx.request;requests=[];errors=[]
    page.set_default_timeout(10000)
    # APIRequestContext accepts per-request timeout, not set_default_timeout.
    def get(url, **kwargs): return api.get(url, timeout=10000, **kwargs)
    def post(url, **kwargs): return api.post(url, timeout=10000, **kwargs)
    page.on("request",lambda r:requests.append((r.method,r.url.split("?")[0])))
    page.on("pageerror",lambda e:errors.append(str(e)))
    before=get(origin+"/api/settings").json()["settings"]
    defaults=get(origin+"/api/settings?layout=v17").json()["defaults"]
    report={"revision":revision,"hardware_enabled":False,"checks":[],
            "geometry_evidence":"Classic renderer with explicitly injected read-only observation; no actuator command",
            "superseded_presentation":"Retired dual legacy draft preview, sliders and duplicated guide groups; current Physical V1 workspace covered by M06"}
    def checkpoint(stage):
        report["last_stage"]=stage
        (output/"v17-m05-calibration.json").write_text(json.dumps(report,indent=2))
        print("M05:",stage,flush=True)
    checkpoint("started")
    bindings={"turn_rate_visual_scale":"TurnRateVisualScale","path_length_scale":"LengthScale",
              "path_width_scale":"PathWidth","base_y":"BaseY","horizon_y":"HorizonY",
              "perspective_scale":"PerspectiveScale","opacity":"Opacity"}
    fixed={"path_length_scale":1,"curve_strength":3.35,"opacity":.94,"path_width_scale":.34,"turn_rate_visual_scale":2.2}
    sample={"steering":0,"throttle":0}
    def current():return get(origin+"/api/settings").json()["settings"]
    def neutral():
        state=runtime.status()
        assert state["hardware_enabled"] is False
        assert all(abs(state["engine"]["motor"][k])<.001 for k in ("left_intended","right_intended")),state
        real=get(origin+"/api/status").json()
        assert real["motor"]["hardware_enabled"] is False and real["motor"]["manual_lease_active"] is False,real["motor"]
        assert not real["ai_mode"]["running"] and not real["ai_mode"]["drive_output_enabled"],real["ai_mode"]
    def field(k):return page.locator("#mdrvOverlay"+bindings[k])
    def shot(name):
        p=output/(name+".png");page.screenshot(path=str(p))
        report["checks"].append({"case":"screenshot","file":p.name,"sha256":hashlib.sha256(p.read_bytes()).hexdigest()})
    def open_editor():
        page.locator("#mdrvOverlaySettingsOpen").click()
        expect(page.locator("#mdrvOverlaySettingsPopup")).to_be_visible()
    def close_editor():
        page.locator("#mdrvOverlaySettingsClose").click()
        expect(page.locator("#mdrvOverlaySettingsPopup")).to_be_hidden()
    def refresh(profile):
        endpoint="/api/status" if profile=="manual" else "/api/ai/status"
        button="#mdrvRefresh" if profile=="manual" else "#aiRefreshStatus"
        with page.expect_response(lambda r:r.request.method=="GET" and r.url.split("?")[0]==origin+endpoint,timeout=10000):
            page.locator(button).click()
    def inject_readonly(route):
        assert route.request.method=="GET",route.request.method
        response=route.fetch(timeout=10000)
        data=response.json()
        assert response.ok, (route.request.url, response.status)
        # Full Classic status is build_status(), not an ok_payload envelope.
        is_ai=route.request.url.split("?")[0].endswith("/api/ai/status")
        if is_ai:
            assert data["ok"] is True and isinstance(data["ai"],dict),data
        else:
            assert data["app"]=="PiSD" and data["code"]=="PISD-OK-000" and isinstance(data["ai_mode"],dict),data
        # Preserve real safety, camera, lease, recording and model state.
        assert data["motor"]["hardware_enabled"] is False
        assert data["motor"]["manual_lease_active"] is False
        a=data.get("ai_mode") or data.get("ai")
        assert a["running"] is False and a["drive_output_enabled"] is False
        if route.request.url.split("?")[0].endswith("/api/ai/status"):
            data["ai"]["last_safe_command"]={**(data["ai"].get("last_safe_command") or {}),**sample}
        else:
            data["motor"]["last_command"]={**(data["motor"].get("last_command") or {}),**sample}
        route.fulfill(response=response,json=data)
    def compare(s,t,profile,settings,motor):
        checkpoint(f"geometry {profile} {s} {t} start")
        settings=deepcopy(settings);motor=deepcopy(motor)
        measured_defaults=deepcopy(defaults["manual_drive"]["overlay"] if profile=="manual" else settings)
        prefix="mdrv" if profile=="manual" else "ai"
        expected=page.evaluate("""i=>PiSDOverlayGeometry.roadGuideGeometry(i)""",
            {"steering":s,"throttle":t,"settings":settings,"defaults":measured_defaults,"motorSettings":motor})
        ids={"surfacePath":"OverlaySurface","leftPath":"OverlayPathWide","rightPath":"OverlayPathGuide","centerPath":"OverlayPath"}
        endpoint="**/api/status" if profile=="manual" else "**/api/ai/status"
        sample.update(steering=s,throttle=t)
        page.route(endpoint,inject_readonly)
        try:
            refresh(profile)
            for key,suffix in ids.items():
                expect(page.locator("#"+prefix+suffix)).to_have_attribute("d",expected[key],timeout=10000)
            actual=page.evaluate("""({prefix,ids})=>{
              const el=s=>document.getElementById(prefix+s);
              const point=s=>[Number(el(s).getAttribute('cx')),Number(el(s).getAttribute('cy'))];
              return {paths:Object.fromEntries(Object.entries(ids).map(([k,v])=>[k,el(v).getAttribute('d')])),
                      opacity:Object.fromEntries(Object.entries(ids).map(([k,v])=>[k,Number(el(v).style.opacity)])),
                      points:{start:point('OverlayStartPoint'),end:point('OverlayEndpoint')},
                      motion:el('PreviewFrame').dataset.overlayMotion};
            }""",{"prefix":prefix,"ids":ids})
            for key in ("start","end"):
                assert all(abs(x-y)<=.0051 for x,y in zip(actual["points"][key],[expected[key]["x"],expected[key]["y"]])),actual
            assert actual["paths"]=={key:expected[key] for key in ids}
            assert actual["motion"]==("reverse" if t<-.02 else "forward" if t>=.02 else "stopped"),actual
            assert all(v==0 if expected["movingReverse"] else v>0 for v in actual["opacity"].values()),actual
            neutral()
            report["checks"].append({"case":"helper_parity","profile":profile,"steering":s,"throttle":t,
                "end":expected["end"],"reverse":expected["movingReverse"],"motor":motor,
                "settings":settings,"defaults":measured_defaults,"actual":actual,
                "path_sha256":hashlib.sha256(expected["centerPath"].encode()).hexdigest(),
                "steering_mode":expected["steeringMode"],"fixture":"read_only_observation"})
            checkpoint(f"geometry {profile} {s} {t} matched")
            return expected
        finally:
            sample.update(steering=0,throttle=0)
            page.unroute(endpoint,inject_readonly)
            refresh(profile)
            expect(page.locator("#"+prefix+"PreviewFrame")).to_have_attribute("data-overlay-motion","stopped",timeout=10000)
            neutral()
    def save_field(key,value):
        # Real Classic editor: no write on draft, explicit Apply then saved
        # settings readback. Keep other legacy and physical values intact.
        checkpoint(f"save {key}={value} start")
        prior=current()
        open_editor();mark=len(requests)
        field(key).fill(str(value))
        assert current()==prior
        assert not [r for r in requests[mark:] if r[0]=="POST"],requests[mark:]
        response_index=page.evaluate("window.__m05SaveResponses.length")
        with page.expect_response(lambda r:r.request.method=="POST" and r.url.endswith("/api/settings"),timeout=10000) as saved:
            page.locator("#mdrvOverlaySettingsApply").click()
        assert saved.value.ok,saved.value.status
        checkpoint(f"save {key} HTTP acknowledged")
        page.wait_for_function("i=>window.__m05SaveResponses[i]?.done===true",arg=response_index,timeout=10000)
        result=page.evaluate("i=>window.__m05SaveResponses[i]",response_index)
        assert result["status"]==saved.value.status and result.get("body",{}).get("ok") is True,result
        after=deepcopy(prior);after["manual_drive"]["overlay"][key]=value
        assert current()==after
        close_editor()
        neutral()
        checkpoint(f"save {key} confirmed and read back")
        return after["manual_drive"]["overlay"]
    def open_classic(profile):
        path="/manual-drive" if profile=="manual" else "/ai-mode"
        page.goto(origin+path,wait_until="domcontentloaded")
        expect(page.locator("#mdrvArm" if profile=="manual" else "#aiEnableMotor")).not_to_be_checked()
        expect(page.locator("#mdrvPreviewFrame" if profile=="manual" else "#aiPreviewFrame")).to_be_visible()
        assert page.evaluate("typeof PiSDOverlayGeometry==='object'")
        if profile=="manual":
            # Wait for the actual saved values to populate the dialog.
            open_editor()
            for key in bindings:
                expect(field(key)).to_have_value(str(current()["manual_drive"]["overlay"][key]).removesuffix(".0"))
            close_editor()
        else:
            refresh(profile)
        neutral()
    try:
        neutral();assert not get(origin+"/api/recording/status").json()["recording"]["running"]
        # Verify access through the supported guarded V17 Settings link.
        page.goto(origin+"/settings?layout=v17&return=manual",wait_until="domcontentloaded")
        expect(page.locator("#v17SettingsStatus")).to_contain_text("Saved settings loaded")
        page.get_by_role("button",name="Diagnostics",exact=True).click()
        page.get_by_role("link",name="Classic Manual Drive",exact=True).click()
        expect(page.locator("#mdrvArm")).not_to_be_checked()
        expect(page.locator("#mdrvOverlaySettingsOpen")).to_be_visible()
        open_classic("manual")
        overlay=deepcopy(before["manual_drive"]["overlay"]);motor=deepcopy(before["motor"])
        if not overlay["enabled"]:
            with page.expect_response(lambda r:r.request.method=="POST" and r.url.endswith("/api/settings"),timeout=10000):
                page.locator("#mdrvOverlayToggle").click()
            overlay["enabled"]=True
            assert current()["manual_drive"]["overlay"]==overlay
        for s,t in ((0,.4),(-.65,.4),(.65,.4),(0,0),(.65,-.4)):
            compare(s,t,"manual",overlay,motor)
        right=compare(.55,.4,"manual",overlay,motor)
        left=compare(-.55,.4,"manual",overlay,motor)
        assert left["end"]["x"]<50<right["end"]["x"]
        for key,value in (("turn_rate_visual_scale",3.1),("path_length_scale",1.4),("path_width_scale",.55),("base_y",85),("horizon_y",42),("perspective_scale",85),("opacity",.6)):
            original=overlay[key]
            overlay=save_field(key,value)
            compare(.55,.4,"manual",overlay,motor)
            overlay=save_field(key,original)
            compare(.55,.4,"manual",overlay,motor)
            report["checks"].append({"case":"classic_numeric_apply_readback_restore","key":key,"tested":value,"restored":original})
        new=8.25 if overlay["turn_rate_visual_scale"]!=8.25 else 8.5
        overlay=save_field("turn_rate_visual_scale",new)
        compare(.55,.4,"manual",overlay,motor)
        # Former focus-highlight sample: verify actual path start against
        # helper after focusing the retained Classic alignment input.
        open_editor();field("base_y").focus();expect(field("base_y")).to_be_focused();close_editor()
        compare(.55,.4,"manual",overlay,motor)
        # Draft reset and dismissal must not persist anything.
        mark=len(requests);prior=current()
        open_editor();field("turn_rate_visual_scale").fill("5.5")
        page.locator("#mdrvOverlaySettingsReset").click()
        expect(field("turn_rate_visual_scale")).to_have_value(str(defaults["manual_drive"]["overlay"]["turn_rate_visual_scale"]))
        close_editor();open_editor();expect(field("turn_rate_visual_scale")).to_have_value(str(new));close_editor()
        assert current()==prior and not [r for r in requests[mark:] if r[0]=="POST"]
        report["checks"].append({"case":"classic_draft_reset_dismiss","saved_settings_unchanged":True})
        # Actual live camera and resized Classic renderer. M06 separately
        # tests the current V17 sticky preview, draft validation and STOP.
        page.locator("#mdrvLiveCamera").click()
        expect(page.locator("#mdrvPreviewFrame")).to_have_attribute("data-preview-mode","live",timeout=15000)
        page.wait_for_function("document.querySelector('#mdrvPreview').naturalWidth>0 && new URL(document.querySelector('#mdrvPreview').src).pathname==='/video_feed'")
        for w,h,phase in ((1440,900,"initial"),(390,844,"narrow"),(1440,900,"restored")):
            page.set_viewport_size({"width":w,"height":h})
            page.locator("#mdrvPreviewFrame").scroll_into_view_if_needed()
            page.wait_for_function("""()=>{const f=document.querySelector('#mdrvPreviewFrame'),a=f.querySelector('img').getBoundingClientRect(),b=f.querySelector('.mdrv-drive-overlay').getBoundingClientRect();return a.width>0&&a.height>0&&['x','y','width','height'].every(k=>Math.abs(a[k]-b[k])<=2)}""")
            compare(.55,.4,"manual",overlay,motor)
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1")
            page.locator("#mdrvStopTop").scroll_into_view_if_needed()
            hit=page.locator("#mdrvStopTop").evaluate("""el=>{const r=el.getBoundingClientRect(),e=document.elementFromPoint(r.x+r.width/2,r.y+r.height/2);return {hit:e===el||el.contains(e),rect:[r.x,r.y,r.width,r.height]}}""")
            assert hit["hit"] and hit["rect"][2]>=44 and hit["rect"][3]>=44,hit
            report["checks"].append({"case":"classic_camera_alignment_and_stop","viewport":[w,h],"stop":hit})
            page.locator("#mdrvPreviewFrame").scroll_into_view_if_needed()
            # Preserve both desktop captures: the evidence index validates every recorded hash.
            shot("v17-m05-classic-"+str(w)+("-restored" if phase=="restored" else ""))
        base=86 if overlay["base_y"]!=86 else 83
        overlay=save_field("base_y",base)
        open_classic("manual")
        compare(0,0,"manual",overlay,motor)
        # Genuine recording with the saved calibration, not simulated
        # observation. No route interception is active during recording.
        page.locator("#mdrvLiveCamera").click()
        expect(page.locator("#mdrvPreviewFrame")).to_have_attribute("data-preview-mode","live",timeout=15000)
        page.locator("#mdrvRecordToggle").click()
        expect(page.locator("#mdrvRecordingIndicator")).to_have_attribute("data-recording","on",timeout=15000)
        state=get(origin+"/api/recording/status").json()["recording"];sid=state["active_session"]["session_id"]
        page.wait_for_timeout(1100)
        page.locator("#mdrvRecordToggle").click()
        expect(page.locator("#mdrvRecordingIndicator")).to_have_attribute("data-recording","off",timeout=15000)
        item=next(x for x in get(origin+"/api/recording/items").json()["collections"]["recordings"] if x["id"].endswith(sid))
        raw=get(origin+"/api/recording/download.zip",params={"kind":"recording","id":item["id"]})
        assert raw.ok
        target=output/"v17-m05-calibrated-recording.zip";target.write_bytes(raw.body())
        expected_overlay={**overlay,"physical_overlay":before["manual_drive"]["physical_overlay"]}
        with zipfile.ZipFile(target) as z:
            assert z.testzip() is None
            prefix=next(name for name in z.namelist() if name.endswith("/manifest.json")).rsplit("/",1)[0]
            manifest=json.loads(z.read(prefix+"/manifest.json"))
            metadata=json.loads(z.read(prefix+"/overlay_settings.json"))
            rows=[json.loads(v) for v in z.read(prefix+"/records.jsonl").splitlines()]
            labels=[json.loads(v) for v in z.read(prefix+"/labels.jsonl").splitlines()]
            assert len(rows)==len(labels)==manifest["frame_count"]>0 and not manifest["running"]
            assert metadata["overlay_settings"]==manifest["overlay_settings"]==expected_overlay
            for row,label in zip(rows,labels):
                assert row["overlay_settings"]==label["overlay_settings"]==expected_overlay
                assert row["training_label"]==label and label["steering"]==label["throttle"]==0
                with Image.open(io.BytesIO(z.read(prefix+"/"+label["frame"]))) as im:im.load()
        report["checks"].append({"case":"production_manual_renderer_and_recording_metadata","frames":len(rows),
            "file":target.name,"sha256":hashlib.sha256(target.read_bytes()).hexdigest(),"overlay":expected_overlay})
        neutral()
        # Retain the original fixed AI profile cases independently of the
        # manual calibration and the actual saved steering-mode fallback.
        open_classic("ai")
        for s,t in ((0,.4),(-.65,.4),(.65,.4),(0,0),(.65,-.4),(.55,.4)):
            compare(s,t,"ai",fixed,motor)
        fallback="arcade_mix" if motor["steering_mode"]!="arcade_mix" else "turn_rate"
        prior=current()
        changed=post(origin+"/api/settings/apply",headers={"X-PiSD-Settings-Transaction":"1"},data={"expected":prior,"changes":{"motor.steering_mode":fallback}})
        assert changed.ok,changed.text()
        updated=current();assert updated["motor"]["steering_mode"]==fallback
        for profile,settings in (("manual",updated["manual_drive"]["overlay"]),("ai",fixed)):
            open_classic(profile)
            for s,t in ((-.35,.4),(0,0),(.35,.4),(.35,-.4)):
                assert compare(s,t,profile,settings,updated["motor"])["steeringMode"]==fallback
        report["checks"].append({"case":"real_saved_motor_mode_fallback","mode":fallback})
        serialized=json.loads(json.dumps([c for c in report["checks"] if c["case"]=="helper_parity"],allow_nan=False))
        replay=page.evaluate("""cases=>cases.map(c=>PiSDOverlayGeometry.roadGuideGeometry({steering:c.steering,throttle:c.throttle,settings:c.settings,defaults:c.defaults,motorSettings:c.motor}))""",serialized)
        assert len(serialized)==len(replay)==41
        for case,g in zip(serialized,replay):
            assert hashlib.sha256(g["centerPath"].encode()).hexdigest()==case["path_sha256"]
            assert g["end"]==case["end"] and g["steeringMode"]==case["steering_mode"] and g["movingReverse"]==case["reverse"]
            assert all(case["actual"]["paths"][key]==g[key] for key in ("leftPath","rightPath","centerPath","surfacePath"))
            assert all(abs(case["actual"]["points"][key][i]-g[key][axis])<=.0051 for key in ("start","end") for i,axis in enumerate(("x","y")))
            assert all(v==0 if g["movingReverse"] else v>0 for v in case["actual"]["opacity"].values())
        report["checks"].append({"case":"serialized_geometry_replay","cases":len(replay),"passed":len(replay)})
        assert not [r for r in requests if r[0]=="POST" and r[1].endswith(("/api/control/manual","/api/ai/start","/api/v17/authority/claim"))],requests
        neutral();assert not errors,errors
    finally:
        # Remove any failed fixture before restoring actual runtime state.
        report["stage_before_cleanup"]=report.get("last_stage")
        checkpoint("cleanup started")
        page.unroute_all()  # Do not suppress errors from outstanding route callbacks.
        if get(origin+"/api/recording/status").json()["recording"].get("active_session"):
            post(origin+"/api/recording/stop",data={})
        post(origin+"/api/control/stop",data={})
        prior=current()
        changes={"manual_drive.overlay."+k:v for k,v in before["manual_drive"]["overlay"].items() if prior["manual_drive"]["overlay"].get(k)!=v}
        if prior["motor"]["steering_mode"]!=before["motor"]["steering_mode"]:
            changes["motor.steering_mode"]=before["motor"]["steering_mode"]
        if changes:
            r=post(origin+"/api/settings/apply",headers={"X-PiSD-Settings-Transaction":"1"},data={"expected":prior,"changes":changes})
            assert r.ok,r.text()
        restored=current();assert restored==before
        def digest(value):return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()
        report["configuration_roundtrip"]={"before_sha256":digest(before),"restored_sha256":digest(restored)}
        neutral();ctx.close()
        report["original_settings_restored"]=True;report["page_errors"]=errors
        (output/"v17-m05-calibration.json").write_text(json.dumps(report,indent=2))
