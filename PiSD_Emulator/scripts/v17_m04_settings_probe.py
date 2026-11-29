"""Real isolated browser settings draft and persistence acceptance."""
import json, hashlib, io, zipfile
from PIL import Image
from pathlib import Path
from playwright.sync_api import expect

def capture_v17_settings(browser,runtime,origin,output,revision):
    output=Path(output);ctx=browser.new_context(viewport={"width":1440,"height":900},accept_downloads=True)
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
        # Reset from a changed draft even if the saved value is already default.
        speed.fill(str(new));page.locator("#v17Reset").click()
        defaults=api.get(origin+"/api/settings?layout=v17").json()["defaults"]
        expect(speed).to_have_value(str(defaults["manual_drive"]["speed"]))
        if float(defaults["manual_drive"]["speed"])!=original:
            page.locator("#v17Discard").click()
        else:
            expect(page.locator("#v17Discard")).to_be_disabled()
        expect(speed).to_have_value(str(original))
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
        # Create an isolated recording; never delete preexisting library data.
        assert api.post(origin+"/api/recording/start",data={"label":"v17_m04_browser","fps":5,"command_source":"v17_actual_command"}).json()["ok"]
        page.wait_for_timeout(1100)
        state=api.get(origin+"/api/recording/status").json()["recording"]
        sid=state["active_session"]["session_id"]
        assert api.post(origin+"/api/recording/stop",data={}).json()["ok"]
        item=next(x for x in api.get(origin+"/api/recording/items").json()["collections"]["recordings"] if x["id"].endswith(sid))
        select("Saved Data")
        page.locator("#v17RefreshFiles").click()
        expect(page.locator("#v17FileSelect option[value='"+item["id"]+"']")).to_have_count(1)
        page.locator("#v17FileSelect").select_option(item["id"])
        with page.expect_download(timeout=15000) as event:page.locator("#v17DownloadZip").click()
        target=output/"v17-m04-library.zip";event.value.save_as(str(target))
        raw=api.get(origin+"/api/recording/download.zip",params={"kind":"recording","id":item["id"]}).body()
        with zipfile.ZipFile(target) as z,zipfile.ZipFile(io.BytesIO(raw)) as other:
            assert z.testzip() is None and {n:z.read(n) for n in z.namelist()}=={n:other.read(n) for n in other.namelist()}
            labels=json.loads(z.read(next(n for n in z.namelist() if n.endswith("/manifest.json"))))
            assert labels["frame_count"]>0 and not labels["running"]
            for n in z.namelist():
                if n.endswith(".jpg"):
                    with Image.open(io.BytesIO(z.read(n))) as im:im.load()
        page.locator("#v17FileKind").select_option("snapshot")
        page.locator("#v17FileKind").select_option("recording")
        page.locator("#v17FileSelect").select_option(item["id"])
        confirm=page.get_by_role("group",name="Confirm destructive action")
        page.locator("#v17DeleteFolder").click();expect(confirm).to_contain_text(item["id"])
        confirm.get_by_role("button",name="Cancel").click()
        assert any(x["id"]==item["id"] for x in api.get(origin+"/api/recording/items").json()["collections"]["recordings"])
        page.locator("#v17DeleteFolder").click();confirm.get_by_role("button",name="Delete permanently").click()
        expect(page.locator("#v17FileSelect option[value='"+item["id"]+"']")).to_have_count(0)
        report["checks"].append({"case":"saved_data_library","file":target.name,"sha256":hashlib.sha256(target.read_bytes()).hexdigest(),"frames":labels["frame_count"]})
        # Conflict from a second real API client, then explicit reload.
        select("Driving");speed.fill(str(.37 if new!=.37 else .38))
        current=api.get(origin+"/api/settings").json()["settings"]
        rival=.39
        assert api.post(origin+"/api/settings/apply",headers={"X-PiSD-Settings-Transaction":"1"},data={"expected":current,"changes":{"manual_drive.speed":rival}}).ok
        page.locator("#v17Apply").click();expect(page.locator("#v17SettingsStatus")).to_contain_text("Saved settings changed")
        expect(page.locator("#v17Apply")).to_be_disabled()
        page.once("dialog",lambda d:d.accept())
        page.locator("#v17Reload").click();expect(page.locator("#v17SettingsStatus")).to_contain_text("Saved settings loaded")
        expect(speed).to_have_value(str(rival))
        report["checks"].append({"case":"concurrent_client_conflict_reload"})
        neutral();assert not errors,errors
    finally:
        if api.get(origin+"/api/recording/status").json()["recording"].get("active_session"):
            api.post(origin+"/api/recording/stop",data={})
        api.post(origin+"/api/control/stop",data={})
        current=api.get(origin+"/api/settings").json()["settings"]
        if current["manual_drive"]["speed"]!=before["manual_drive"]["speed"]:
            r=api.post(origin+"/api/settings/apply",headers={"X-PiSD-Settings-Transaction":"1"},data={"expected":current,"changes":{"manual_drive.speed":before["manual_drive"]["speed"]}})
            assert r.ok,r.text()
        ctx.close()
        report["page_errors"]=errors
        (output/"v17-m04-settings.json").write_text(json.dumps(report,indent=2))
