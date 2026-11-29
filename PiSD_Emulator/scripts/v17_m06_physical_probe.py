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
        page.get_by_role("button",name="Overlays",exact=True).click()
    def shot(name):
        p=output/(name+".png");page.screenshot(path=str(p))
        report["checks"].append({"file":p.name,"sha256":hashlib.sha256(p.read_bytes()).hexdigest()})
    def field(k):return page.locator('[data-field="manual_drive.physical_overlay.'+k+'"]')
    try:
        page.goto(origin+"/settings?layout=v17&return=manual",wait_until="domcontentloaded")
        expect(page.locator("#v17SettingsStatus")).to_contain_text("Saved settings loaded")
        select_overlay();expect(field("engine")).to_have_value('"legacy"')
        expect(page.locator("#v17PhysicalDiagram")).to_be_hidden()
        mark=len(requests)
        field("engine").select_option('"physical_v1"')
        expect(page.locator("#v17PhysicalDiagram")).to_be_visible()
        expect(page.locator("#v17CalGeometryStatus")).to_contain_text("Experimental V1")
        field("camera_height").fill(".31")
        page.locator("#v17CalLive").click()
        expect(page.locator("#v17CalImage")).to_be_visible(timeout=15000)
        for s,t in ((0,.4),(-.3,.4),(.3,.4),(0,0),(.5,-.4)):
            page.locator("#v17CalSteering").fill(str(s));page.locator("#v17CalThrottle").fill(str(t))
            result=page.evaluate("""({s,t,p,motor,camera})=>{
                const image=document.getElementById('v17CalImage');
                const g=PiSDPhysicalGeometry.geometry(p,image.naturalWidth,image.naturalHeight,s,t,motor,camera);
                const paths=PiSDPhysicalGeometry.paths(g);
                return {g,paths,actual:Object.fromEntries([...document.querySelectorAll('#v17PhysicalGuide path')].map(x=>[x.dataset.physical,x.getAttribute('d')]))};
            }""",{"s":s,"t":t,"p":{**before["manual_drive"]["physical_overlay"],"camera_height":.31},"motor":before["motor"],"camera":before["camera"]})
            assert result["g"]["ok"] and result["paths"]==result["actual"]
            if t<=0:assert not result["paths"]["surface"] and not result["paths"]["center"]
            report["checks"].append({"case":"physical_geometry","s":s,"t":t,**result})
        page.locator("#v17CalThrottle").fill(".4");page.locator("#v17CalSteering").fill(".3")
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
        page.locator("#v17CalFreeze").click()
        assert not [r for r in requests[mark:] if r[0]=="POST"]
        assert api.get(origin+"/api/settings").json()["settings"]==before
        neutral()
        with page.expect_request(lambda r:r.method=="POST" and r.url.endswith("/api/settings/apply")) as sent:page.locator("#v17Apply").click()
        assert sent.value.post_data_json["changes"]=={"manual_drive.physical_overlay.engine":"physical_v1","manual_drive.physical_overlay.camera_height":.31}
        expect(page.locator("#v17SettingsStatus")).to_contain_text("Applied and read back")
        after=deepcopy(before);after["manual_drive"]["physical_overlay"].update(engine="physical_v1",camera_height=.31)
        assert api.get(origin+"/api/settings").json()["settings"]==after
        page.reload(wait_until="domcontentloaded");expect(page.locator("#v17SettingsStatus")).to_contain_text("Saved settings loaded")
        select_overlay();expect(field("engine")).to_have_value('"physical_v1"');expect(field("camera_height")).to_have_value("0.31")
        field("engine").select_option('"legacy"');expect(page.locator("#v17PhysicalDiagram")).to_be_hidden()
        page.locator("#v17Discard").click();expect(field("engine")).to_have_value('"physical_v1"')
        neutral();assert not errors,errors
        report["checks"].append({"case":"draft_apply_reload_discard","changes":sent.value.post_data_json["changes"]})
    finally:
        current=api.get(origin+"/api/settings").json()["settings"]
        changes={"manual_drive.physical_overlay."+k:v for k,v in before["manual_drive"]["physical_overlay"].items() if current["manual_drive"]["physical_overlay"].get(k)!=v}
        if changes:
            r=api.post(origin+"/api/settings/apply",headers={"X-PiSD-Settings-Transaction":"1"},data={"expected":current,"changes":changes});assert r.ok,r.text()
        restored=api.get(origin+"/api/settings").json()["settings"];assert restored==before
        def digest(v):return hashlib.sha256(json.dumps(v,sort_keys=True,separators=(",",":")).encode()).hexdigest()
        report["configuration_roundtrip"]={"before":digest(before),"restored":digest(restored)}
        neutral();ctx.close();report["page_errors"]=errors
        (output/"v17-m06-physical.json").write_text(json.dumps(report,indent=2))
