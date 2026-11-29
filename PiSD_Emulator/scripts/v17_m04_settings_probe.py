"""Real isolated browser settings draft and persistence acceptance."""
import json, hashlib
from pathlib import Path
from playwright.sync_api import expect

def capture_v17_settings(browser,runtime,origin,output,revision):
    output=Path(output);ctx=browser.new_context(viewport={"width":1440,"height":900})
    page=ctx.new_page();api=ctx.request;requests=[];errors=[]
    page.on("request",lambda r:requests.append((r.method,r.url.split("?")[0])))
    page.on("pageerror",lambda e:errors.append(str(e)))
    report={"revision":revision,"checks":[],"hardware_enabled":False}
    before=api.get(origin+"/api/settings").json()["settings"]
    def neutral():
        state=runtime.status()
        assert state["hardware_enabled"] is False
        assert all(abs(state["engine"]["motor"][k])<.001 for k in ("left_intended","right_intended"))
    def select(name):page.locator("[data-category]").filter(has_text=name).click()
    try:
        page.goto(origin+"/drive?mode=manual",wait_until="domcontentloaded")
        page.get_by_role("link",name="Settings",exact=True).click()
        expect(page.locator("#v17SettingsStatus")).to_contain_text("Saved settings loaded.",timeout=15000)
        neutral()
        for name in ("AI Model","Camera","Overlays","Driving","Recording","Saved Data","Diagnostics"):
            select(name);expect(page.locator("[data-settings-category='"+name+"']")).to_be_visible()
        select("Driving");speed=page.locator('[data-field="manual_drive.speed"]')
        original=float(before["manual_drive"]["speed"]);new=.31 if original!=.31 else .32
        mark=len(requests)
        speed.fill(str(new));expect(page.locator("#v17DraftCount")).to_have_text("1 unsaved changes")
        page.locator("#v17Discard").click();expect(speed).to_have_value(str(original))
        page.locator("#v17Reset").click();page.locator("#v17Discard").click()
        assert not [r for r in requests[mark:] if r[0]=="POST"]
        speed.fill(str(new));page.locator("#v17Apply").click()
        expect(page.locator("#v17SettingsStatus")).to_contain_text("Applied and read back",timeout=15000)
        writes=[r for r in requests[mark:] if r[0]=="POST"]
        assert len(writes)==1 and writes[0][1].endswith("/api/settings/apply"),writes
        assert api.get(origin+"/api/settings").json()["settings"]["manual_drive"]["speed"]==new
        page.reload(wait_until="domcontentloaded");expect(page.locator("#v17SettingsStatus")).to_contain_text("Saved settings loaded")
        select("Driving");expect(speed).to_have_value(str(new));neutral()
        report["checks"].append({"case":"draft_discard_reset_apply_reload","posts":writes})
        for w,h in ((1440,900),(390,844)):
            page.set_viewport_size({"width":w,"height":h})
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth+1")
            p=output/f"v17-m04-settings-{w}.png";page.screenshot(path=str(p))
            report["checks"].append({"case":"viewport","size":[w,h],"file":p.name,"sha256":hashlib.sha256(p.read_bytes()).hexdigest()})
        assert not errors,errors
    finally:
        api.post(origin+"/api/control/stop",data={})
        current=api.get(origin+"/api/settings").json()["settings"]
        if current["manual_drive"]["speed"]!=before["manual_drive"]["speed"]:
            r=api.post(origin+"/api/settings/apply",headers={"X-PiSD-Settings-Transaction":"1"},data={"expected":current,"changes":{"manual_drive.speed":before["manual_drive"]["speed"]}})
            assert r.ok,r.text()
        ctx.close()
        report["page_errors"]=errors
        (output/"v17-m04-settings.json").write_text(json.dumps(report,indent=2))
