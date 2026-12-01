"""Actual browser qualification of the experimental visual-only engine."""
import json,hashlib
from pathlib import Path
from copy import deepcopy
from playwright.sync_api import expect

def capture_v17_physical(browser,runtime,origin,output,revision):
    output=Path(output);ctx=browser.new_context(viewport={"width":1440,"height":900})
    page=ctx.new_page();api=ctx.request;requests=[];errors=[]
    page.on("request",lambda r:requests.append((r.method,r.url.split("?")[0])))
    page.on("pageerror",lambda e:errors.append(str(e)))
    before=api.get(origin+"/api/settings").json()["settings"]
    report={"revision":revision,"hardware_enabled":False,"checks":[]}
    def neutral():
        s=runtime.status()
        assert s["hardware_enabled"] is False
        assert all(abs(s["engine"]["motor"][k])<.001 for k in ("left_intended","right_intended"))
    def select_overlay():
        category=page.get_by_role("button",name="Overlays",exact=True)
        category.click()
        # The approved hover-expanded rail floats over content. Dismiss
        # it via the real keyboard interaction before using the workspace.
        category.press("Escape")
        expect(page.locator("#v17SidebarToggle")).to_have_attribute("aria-expanded","false")
        expect(page.locator("#v17SidebarToggle")).to_be_focused()
        page.wait_for_function("""()=>{
            const rail=document.getElementById("v17SettingsSidebar");
            return rail.dataset.expanded==="false"&&Math.abs(rail.getBoundingClientRect().width-56)<=1;
        }""",timeout=10000)
    def shot(name):
        p=output/(name+".png");page.screenshot(path=str(p))
        report["checks"].append({"file":p.name,"sha256":hashlib.sha256(p.read_bytes()).hexdigest()})
    def field(k):return page.locator('[data-field="manual_drive.physical_overlay.'+k+'"]')
    try:
        page.goto(origin+"/settings?layout=v17&return=manual",wait_until="domcontentloaded")
        expect(page.locator("#v17SettingsStatus")).to_contain_text("Saved settings loaded")
        select_overlay()
        # Physical V1 is now the owner-selected sole calibration preview.
        # The configured engine remains preserved; physical use is still
        # gated independently of this emulator-only workspace.
        expect(field("engine")).to_have_count(0)
        expect(page.locator("#v17PhysicalDiagram")).to_be_visible()
        expect(page.locator("#v17CalNote")).to_contain_text("Experimental")
        expect(page.locator("#v17CalGeometryStatus")).to_contain_text("Configured")
        mark=len(requests)
        page.locator("#v17CalShow").check()
        field("camera_height").fill("0.31")
        page.locator("#v17CalLive").click()
        expect(page.locator("#v17CalImage")).to_be_visible(timeout=15000)
        for s,t in ((0,.4),(-.3,.4),(.3,.4),(0,0),(.5,-.4),(.1,.6)):
            page.locator("#v17CalSteering").fill(str(s));page.locator("#v17CalThrottle").fill(str(t))
            result=page.evaluate("""({s,t,p,motor,camera})=>{
                const image=document.getElementById('v17CalImage');
                const g=PiSDPhysicalGeometry.calibrationGeometry(p,image.naturalWidth,image.naturalHeight,s,t,motor,camera);
                const paths=PiSDPhysicalGeometry.paths(g);
                return {inputs:{p,w:image.naturalWidth,h:image.naturalHeight,s,t,motor,camera},g,paths,actual:Object.fromEntries([...document.querySelectorAll('#v17PhysicalGuide path')].map(x=>[x.dataset.physical,x.getAttribute('d')]))};
            }""",{"s":s,"t":t,"p":{**before["manual_drive"]["physical_overlay"],"camera_height":.31},"motor":before["motor"],"camera":before["camera"]})
            assert result["g"]["ok"] and result["paths"]==result["actual"]
            if t<0:
                assert result["g"]["previewKind"]=="reverse"
                assert not result["paths"]["surface"] and not result["paths"]["center"]
                expect(page.locator("#v17PhysicalGuide")).to_have_attribute("hidden","")
            elif t==0:
                assert result["g"]["previewKind"]=="reference",result
                assert result["paths"]["surface"] and result["paths"]["center"]
                assert abs(result["g"]["referenceNominalSpan"]-.25*result["inputs"]["p"]["maximum_speed"]*result["inputs"]["p"]["lookahead"])<1e-9
                expect(page.locator("#v17PhysicalProjectionNotice")).to_contain_text("Reference corridor")
            elif result["g"]["previewKind"]=="unavailable":
                assert not result["paths"]["surface"] and result["g"]["referenceReason"]=="Trajectory outside camera view"
                expect(page.locator("#v17PhysicalProjectionNotice")).to_contain_text("outside")
            else:
                assert result["g"]["previewKind"]=="trajectory" and result["paths"]["surface"]
                expect(page.locator("#v17PhysicalGuide")).not_to_have_attribute("hidden","")
            if (s,t)==(.1,.6):
                assert all(result["paths"][k] for k in ("center","left","right","surface"))
            report["checks"].append({"case":"physical_geometry","s":s,"t":t,"notice":page.locator("#v17PhysicalProjectionNotice").inner_text(),**result})
        # Range inputs reject leading-dot values; use canonical numeric strings.
        page.locator("#v17CalThrottle").fill("0.6");page.locator("#v17CalSteering").fill("0.1")
        # Exercise every physical field; keep all draft changes local.
        pairs=(("camera_height",.35),("pitch",15),("horizontal_fov",70),("forward_offset",.15),("optical_y",.2),
               ("wheel_track",.24),("corridor_width",.22),("turn_correction",1.2),("maximum_speed",1.1),("lookahead",1.5),("opacity",.6))
        page.locator('details[data-advanced="true"] > summary').click()
        for key,value in pairs:
            el=field(key);prior=el.input_value()
            slider=page.locator('[data-physical-slider="manual_drive.physical_overlay.'+key+'"]')
            slider.fill(str(value))
            assert abs(float(el.input_value())-value)<1e-9
            el.focus()
            tab="side" if key in ("camera_height","pitch","forward_offset") else "image" if key in ("optical_y","opacity") else "top"
            expect(page.locator("#v17CalDiagramTitle")).to_have_text(tab.title()+" geometry")
            if key=="optical_y":
                page.locator('[data-physical-tab="side"]').click()
                rays=page.locator("#v17PhysicalDiagram [data-role='fov_edge']").evaluate_all("els=>els.map(e=>Math.atan2(Number(e.getAttribute('y2'))-Number(e.getAttribute('y1')),Number(e.getAttribute('x2'))-Number(e.getAttribute('x1')))*180/Math.PI)")
                assert len(rays)==2
                k=page.evaluate("""p=>PiSDPhysicalGeometry.intrinsics(p,document.getElementById('v17CalImage').naturalWidth,document.getElementById('v17CalImage').naturalHeight)""",{**before["manual_drive"]["physical_overlay"],"optical_y":value})
                assert abs(rays[0]-(before["manual_drive"]["physical_overlay"]["pitch"]-k["topAngle"]))<1e-7
                assert abs(rays[1]-(before["manual_drive"]["physical_overlay"]["pitch"]+k["bottomAngle"]))<1e-7
                report["checks"].append({"case":"offcenter_vertical_rays","rays":rays,"intrinsics":k})
            report["checks"].append({"case":"slider_pair","key":key,"numeric":float(el.input_value()),"slider":float(slider.input_value()),"focus_tab":tab})
            el.fill(prior)
        assert all(page.locator('#v17PhysicalGuide [data-physical="'+k+'"]').get_attribute("d") for k in ("center","left","right","surface"))
        expect(page.locator("#v17PhysicalGuide")).not_to_have_attribute("hidden","")
        # Exercise the actual resting guide, not only moving inputs.
        page.locator("#v17CalZero").click()
        def surface():return page.locator('#v17PhysicalGuide [data-physical="surface"]').get_attribute("d")
        baseline=surface()
        assert baseline
        for key in ("corridor_width","maximum_speed","lookahead"):
            el=field(key);prior=el.input_value()
            el.fill(str(float(prior)*.5))
            assert surface() and surface()!=baseline,(key,prior)
            el.fill(prior)
            assert surface()==baseline,key
        report["checks"].append({"case":"stationary_parameter_sensitivity","parameters":["corridor_width","maximum_speed","lookahead"],"restored_path":True})
        page.locator("#v17CalThrottle").fill("0.6");page.locator("#v17CalSteering").fill("0.1")
        for tab in ("side","top","image"):
            page.locator('[data-physical-tab="'+tab+'"]').click()
            expect(page.locator("#v17CalDiagramTitle")).to_have_text(tab.title()+" geometry")
            assert page.locator("#v17PhysicalDiagram").locator("line,path").count()>0
            shot("v17-m06-"+tab)
        for w,h in ((1440,900),(390,844)):
            page.set_viewport_size({"width":w,"height":h})
            page.locator("#v17CalFrame").scroll_into_view_if_needed()
            rect=page.evaluate("""()=>{const a=document.querySelector('#v17CalImage').getBoundingClientRect(),b=document.querySelector('#v17CalGuide').getBoundingClientRect(),e=document.querySelector('#v17SettingsStop'),r=e.getBoundingClientRect(),hit=document.elementFromPoint(r.x+r.width/2,r.y+r.height/2);return {delta:Math.max(...['x','y','width','height'].map(k=>Math.abs(a[k]-b[k]))),overflow:document.documentElement.scrollWidth>innerWidth+1,streams:document.querySelectorAll('img[src="/video_feed"]').length,stop:r.top>=0&&r.bottom<=innerHeight&&(hit===e||e.contains(hit))}}""")
            assert rect["delta"]<=1 and not rect["overflow"] and rect["streams"]==1 and rect["stop"],rect
            report["checks"].append({"case":"alignment","viewport":[w,h],**rect});shot("v17-m06-"+str(w))
        # Verify the retained mobile preview and STOP during control scrolling.
        field("opacity").focus()
        page.locator(".v17-calibration-controls").evaluate("el=>el.scrollIntoView({block:'end'})")
        mobile=page.evaluate("""()=>{const f=document.querySelector('#v17CalFrame').getBoundingClientRect(),h=document.querySelector('.st-topbar').getBoundingClientRect(),e=document.querySelector('#v17SettingsStop'),r=e.getBoundingClientRect(),hit=document.elementFromPoint(r.x+r.width/2,r.y+r.height/2);return {preview:f.top>=h.bottom-1&&f.bottom<=innerHeight+1,stop:r.top>=0&&r.bottom<=innerHeight&&(hit===e||e.contains(hit)),frame:[f.top,f.bottom],headerBottom:h.bottom}}""")
        assert mobile["preview"] and mobile["stop"],mobile
        report["checks"].append({"case":"mobile_control_scroll",**mobile});shot("v17-m06-mobile-controls")
        page.locator("#v17CalFreeze").click()
        assert not [r for r in requests[mark:] if r[0]=="POST"]
        assert api.get(origin+"/api/settings").json()["settings"]==before
        neutral()
        with page.expect_request(lambda r:r.method=="POST" and r.url.endswith("/api/settings/apply")) as sent:page.locator("#v17Apply").click()
        expected_changes={"manual_drive.physical_overlay.camera_height":.31}
        if not before["manual_drive"]["overlay"]["enabled"]:
            expected_changes["manual_drive.overlay.enabled"]=True
        assert sent.value.post_data_json["changes"]==expected_changes
        expect(page.locator("#v17SettingsStatus")).to_have_text("Overlays saved.")
        after=deepcopy(before);after["manual_drive"]["physical_overlay"]["camera_height"]=.31
        after["manual_drive"]["overlay"]["enabled"]=True
        assert api.get(origin+"/api/settings").json()["settings"]==after
        page.reload(wait_until="domcontentloaded");expect(page.locator("#v17SettingsStatus")).to_contain_text("Saved settings loaded")
        select_overlay();expect(field("engine")).to_have_count(0);expect(field("camera_height")).to_have_value("0.31")
        expect(page.locator("#v17PhysicalDiagram")).to_be_visible()
        field("camera_height").fill("0.35")
        page.locator("#v17Discard").click();expect(field("camera_height")).to_have_value("0.31")
        assert api.get(origin+"/api/settings").json()["settings"]==after
        neutral();assert not errors,errors
        report["checks"].append({"case":"draft_apply_reload_discard","changes":sent.value.post_data_json["changes"]})
        # Replay immutable serialized inputs after all draft changes.
        cases=json.loads(json.dumps([c for c in report["checks"] if c.get("case")=="physical_geometry"],allow_nan=False))
        replay=page.evaluate("cases=>cases.map(c=>{const i=c.inputs;return PiSDPhysicalGeometry.paths(PiSDPhysicalGeometry.calibrationGeometry(i.p,i.w,i.h,i.s,i.t,i.motor,i.camera))})",cases)
        assert len(cases)==len(replay)==6 and all(c["actual"]==r for c,r in zip(cases,replay))
        report["checks"].append({"case":"serialized_replay","passed":len(replay)})
    finally:
        current=api.get(origin+"/api/settings").json()["settings"]
        changes={"manual_drive.physical_overlay."+k:v for k,v in before["manual_drive"]["physical_overlay"].items() if current["manual_drive"]["physical_overlay"].get(k)!=v}
        if current["manual_drive"]["overlay"]["enabled"]!=before["manual_drive"]["overlay"]["enabled"]:
            changes["manual_drive.overlay.enabled"]=before["manual_drive"]["overlay"]["enabled"]
        if changes:
            r=api.post(origin+"/api/settings/apply",headers={"X-PiSD-Settings-Transaction":"1"},data={"expected":current,"changes":changes});assert r.ok,r.text()
        restored=api.get(origin+"/api/settings").json()["settings"];assert restored==before
        def digest(v):return hashlib.sha256(json.dumps(v,sort_keys=True,separators=(",",":")).encode()).hexdigest()
        report["configuration_roundtrip"]={"before":digest(before),"restored":digest(restored)}
        neutral();ctx.close();report["page_errors"]=errors
        (output/"v17-m06-physical.json").write_text(json.dumps(report,indent=2))
