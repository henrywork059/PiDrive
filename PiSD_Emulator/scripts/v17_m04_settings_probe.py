"""Real isolated browser settings draft and persistence acceptance."""
import json, hashlib, io, zipfile
from PIL import Image
from pathlib import Path
from playwright.sync_api import expect
from unittest.mock import patch
from copy import deepcopy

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
        expect(page.locator("#v17DraftCount")).to_have_text("No changes")
        expect(page.locator("#v17Apply")).to_be_disabled()
        for name in ("AI Model","Camera","Overlays","Driving","Recording","Saved Data","Diagnostics"):
            select(name);expect(page.locator("[data-settings-category='"+name+"']")).to_be_visible()
        select("Driving");speed=page.locator('[data-field="manual_drive.speed"]')
        # Driving mode belongs to the cockpit dock, not this Settings
        # category. Inspect actual grouped rows and all visible labels.
        layout=page.evaluate("""() => {
          const section=document.querySelector('[data-settings-category="Driving"]');
          const grids=[...section.querySelectorAll('.v17-setting-rows')].filter(el=>el.getClientRects().length);
          return {
            grids:grids.map(grid=>{
              // auto-fit can report zero-sized empty tracks. Preserve the
              // raw computed tracks and inspect actual occupied rows.
              const tracks=getComputedStyle(grid).gridTemplateColumns.trim().split(/\\s+/).map(value=>parseFloat(value));
              const g=grid.getBoundingClientRect();
              const rows=[...grid.children].filter(el=>el.getClientRects().length).map(el=>{
                const r=el.getBoundingClientRect();
                return {width:r.width,height:r.height,x:r.x,y:r.y,
                  contained:r.left>=g.left-1&&r.right<=g.right+1&&r.top>=g.top-1&&r.bottom<=g.bottom+1};
              });
              const columns=tracks.filter(width=>width>0);
              return {columns:columns.length,columnWidths:columns,rawTracks:tracks,
                emptyTracks:tracks.length-columns.length,rows};
            }),
            obsoleteModeControls:section.querySelectorAll('[data-field="ai_mode.output_mode"]').length,
            categoryTargets:[...document.querySelectorAll('.v17-settings-categories button')].map(b=>({
              name:b.textContent.trim(),width:b.getBoundingClientRect().width,height:b.getBoundingClientRect().height
            })),
            clippedLabels:grids.flatMap(grid=>[...grid.querySelectorAll('label')].filter(label=>label.scrollWidth>label.clientWidth+1).map(label=>label.textContent.trim()))
          };
        }""")
        assert layout["grids"] and layout["obsoleteModeControls"]==0,layout
        for grid in layout["grids"]:
            assert 1<=grid["columns"]<=4 and all(width>=250 for width in grid["columnWidths"]),grid
            assert grid["rows"] and all(row["width"]>=250 and row["height"]>0 and row["contained"] for row in grid["rows"]),grid
            # A collapsed track must not contain an actual row. Verify
            # measured occupied x positions against the nonzero track count.
            positions=[]
            for row in grid["rows"]:
                if not any(abs(row["x"]-x)<=1 for x in positions):positions.append(row["x"])
            assert len(positions)==grid["columns"],grid
        assert all(t["height"]>=44 and t["width"]>=44 for t in layout["categoryTargets"]),layout
        assert not layout["clippedLabels"],layout
        report["checks"].append({"case":"desktop_settings_geometry","viewport":[1440,900],**layout})
        original_theme=page.locator("body").get_attribute("data-pisd-theme")
        for theme in ("dark","light","contrast"):
            page.locator("body").evaluate("(body,theme)=>body.dataset.pisdTheme=theme",theme)
            theme_file=output/f"v17-m04-settings-theme-{theme}.png"
            page.screenshot(path=str(theme_file))
            report["checks"].append({"case":"theme_render","theme":theme,"file":theme_file.name,"sha256":hashlib.sha256(theme_file.read_bytes()).hexdigest()})
        page.locator("body").evaluate("(body,theme)=>{if(theme===null)delete body.dataset.pisdTheme;else body.dataset.pisdTheme=theme}",original_theme)
        original=float(before["manual_drive"]["speed"]);new=.31 if original!=.31 else .32
        mark=len(requests)
        speed.fill(str(new));expect(page.locator("#v17DraftCount")).to_have_text("1 unsaved")
        expect(page.locator("#v17Apply")).to_be_enabled()
        original_theme=page.locator("body").get_attribute("data-pisd-theme")
        for theme in ("dark","light","contrast"):
            page.locator("body").evaluate("(body,theme)=>body.dataset.pisdTheme=theme",theme)
            contrast=page.locator("#v17Apply").evaluate("""button => {
              const luminance=value=>{
                const c=value.match(/[\\d.]+/g).slice(0,3).map(channel=>{
                  channel=Number(channel)/255;
                  return channel<=.04045?channel/12.92:Math.pow((channel+.055)/1.055,2.4);
                });
                return .2126*c[0]+.7152*c[1]+.0722*c[2];
              };
              const style=getComputedStyle(button),fg=luminance(style.color),bg=luminance(style.backgroundColor);
              return {foreground:style.color,background:style.backgroundColor,ratio:(Math.max(fg,bg)+.05)/(Math.min(fg,bg)+.05)};
            }""")
            assert contrast["ratio"]>=4.5,(theme,contrast)
            report["checks"].append({"case":"apply_button_contrast","theme":theme,**contrast})
        page.locator("body").evaluate("(body,theme)=>{if(theme===null)delete body.dataset.pisdTheme;else body.dataset.pisdTheme=theme}",original_theme)
        page.locator("#v17Discard").click();expect(speed).to_have_value(str(original))
        # Reset from a changed draft even if the saved value is already default.
        speed.fill(str(new));page.locator("#v17Reset").click()
        defaults=api.get(origin+"/api/settings?layout=v17").json()["defaults"]
        expect(speed).to_have_value(str(defaults["manual_drive"]["speed"]))
        # Other fields may also differ from defaults. Never assume a
        # category is default merely because speed is default.
        if page.locator("#v17Discard").is_enabled():
            page.locator("#v17Discard").click()
        expect(page.locator("#v17DraftCount")).to_have_text("No changes")
        expect(speed).to_have_value(str(original))
        assert not [r for r in requests[mark:] if r[0]=="POST"]
        speed.fill("2");page.locator("#v17Apply").click()
        expect(page.locator("#v17SettingsStatus")).to_contain_text("Invalid value: "+speed.evaluate("el=>el.labels[0].textContent.trim()"))
        assert not [r for r in requests[mark:] if r[0]=="POST"]
        speed.fill(str(new))
        with page.expect_request(lambda r:r.method=="POST" and r.url.endswith("/api/settings/apply")) as sent:
            page.locator("#v17Apply").click()
        assert sent.value.post_data_json["changes"]=={"manual_drive.speed":new},sent.value.post_data_json
        expect(page.locator("#v17SettingsStatus")).to_have_text("Driving saved.",timeout=15000)
        writes=[r for r in requests[mark:] if r[0]=="POST"]
        assert len(writes)==1 and writes[0][1].endswith("/api/settings/apply"),writes
        expected=deepcopy(before);expected["manual_drive"]["speed"]=new
        assert api.get(origin+"/api/settings").json()["settings"]==expected
        page.reload(wait_until="domcontentloaded");expect(page.locator("#v17SettingsStatus")).to_contain_text("Saved settings loaded")
        select("Driving");expect(speed).to_have_value(str(new))
        expect(page.locator("#v17DraftCount")).to_have_text("No changes");neutral()
        report["checks"].append({"case":"draft_discard_reset_apply_reload","posts":writes})
        for w,h in ((1440,900),(390,844)):
            page.set_viewport_size({"width":w,"height":h})
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth+1")
            stop=page.locator("#v17SettingsStop").bounding_box()
            assert stop and stop["width"]>=44 and stop["height"]>=44,(w,h,stop)
            assert page.locator("[data-settings-category='Driving']").is_visible()
            p=output/f"v17-m04-settings-{w}.png";page.screenshot(path=str(p))
            report["checks"].append({"case":"viewport","size":[w,h],"file":p.name,"sha256":hashlib.sha256(p.read_bytes()).hexdigest()})
        # Exercise real service failure/rollback/retry from the browser.
        page.set_viewport_size({"width":1440,"height":900})
        select("Camera")
        fps=page.locator('[data-field="camera.live_preview_fps"]')
        camera=runtime._app.config["pisd_services"]["camera"]
        old_fps=expected["camera"]["live_preview_fps"];next_fps=17 if old_fps!=17 else 18
        prior=camera.config.as_dict();original_apply=camera.apply_settings
        def fail_once(data,restart=True):
            if data.get("live_preview_fps")==next_fps:
                original_apply(data,restart)
                return False,"M04 injected failure after mutation",camera.get_config()
            return original_apply(data,restart)
        # Preserve another category's invalid raw draft even when Camera
        # saves successfully; only the scoped Camera field may be sent.
        select("Driving");speed.fill("")
        select("Camera")
        expect(page.locator("#v17DraftCount")).to_have_text("No changes · 1 in other categories")
        fps.fill(str(next_fps))
        with patch.object(camera,"apply_settings",side_effect=fail_once):
            with page.expect_response(lambda r:r.request.method=="POST" and r.url.endswith("/api/settings/apply")) as failure:
                page.locator("#v17Apply").click()
            assert failure.value.status==500 and failure.value.json()["rollback_confirmed"] is True
            expect(page.locator("#v17SettingsStatus")).to_contain_text("Draft retained.")
            expect(page.locator("#v17Apply")).to_be_enabled()
        assert camera.config.as_dict()==prior
        assert api.get(origin+"/api/settings").json()["settings"]==expected
        expect(fps).to_have_value(str(next_fps))
        with page.expect_request(lambda r:r.method=="POST" and r.url.endswith("/api/settings/apply")) as retry:
            page.locator("#v17Apply").click()
        assert retry.value.post_data_json["changes"]=={"camera.live_preview_fps":next_fps}
        expect(page.locator("#v17SettingsStatus")).to_have_text("Camera saved.",timeout=15000)
        select("Driving");expect(speed).to_have_value("")
        expect(page.locator("#v17DraftCount")).to_have_text("1 unsaved")
        page.locator("#v17Discard").click();expect(speed).to_have_value(str(new))
        select("Camera")
        assert camera.config.as_dict()["live_preview_fps"]==next_fps
        report["checks"].append({"case":"category_scoped_save_preserves_invalid_other_draft","changes":retry.value.post_data_json["changes"],"other_draft_retained":True})
        fps.fill(str(old_fps));page.locator("#v17Apply").click()
        expect(page.locator("#v17SettingsStatus")).to_have_text("Camera saved.",timeout=15000)
        assert camera.config.as_dict()==prior and api.get(origin+"/api/settings").json()["settings"]==expected
        neutral();report["checks"].append({"case":"real_service_failure_rollback_retry","rollback_confirmed":True,"restored_original_camera_config":True})
        # Create an isolated recording; never delete preexisting library data.
        assert api.post(origin+"/api/recording/start",data={"label":"v17_m04_browser","fps":5,"command_source":"v17_actual_command"}).json()["ok"]
        page.wait_for_timeout(1100)
        state=api.get(origin+"/api/recording/status").json()["recording"]
        sid=state["active_session"]["session_id"]
        assert api.post(origin+"/api/recording/stop",data={}).json()["ok"]
        item=next(x for x in api.get(origin+"/api/recording/items").json()["collections"]["recordings"] if x["id"].endswith(sid))
        select("Saved Data")
        # Entering from another category must populate the actual inventory
        # without requiring a second explicit Refresh action.
        expect(page.locator("#v17FileSelect option[value='"+item["id"]+"']")).to_have_count(1,timeout=15000)
        expect(page.locator("#v17DownloadZip")).to_be_enabled(timeout=15000)
        report["checks"].append({"case":"saved_data_sidebar_entry_refresh","collection":item["id"],"automatic_inventory":True})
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
        report["checks"].append({"case":"saved_data_library","file":target.name,"sha256":hashlib.sha256(target.read_bytes()).hexdigest(),"frames":labels["frame_count"],"api_member_parity":True,"cancel_confirm_delete":True})
        p=output/"v17-m04-saved-data.png";page.screenshot(path=str(p))
        report["checks"].append({"case":"saved_data_screenshot","file":p.name,"sha256":hashlib.sha256(p.read_bytes()).hexdigest()})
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
        select("Driving")
        correction_link=page.locator("a[data-v17-stop-transition='classic']").filter(has_text="Advanced correction")
        expect(correction_link).to_be_visible()
        # A second real V17 context creates virtual manual output so this
        # Classic handoff exercises the settings page's STOP guard while
        # output is active, not only in the neutral case.
        active_page=ctx.new_page()
        active_page.goto(origin+"/drive?mode=manual",wait_until="domcontentloaded")
        expect(active_page.locator("body")).to_have_attribute("data-pisd-v17-ready","true")
        # Startup may claim a neutral virtual lease; no hidden-checkbox
        # click or motor request is synthesized by the test.
        expect(active_page.locator("body")).to_have_attribute("data-v17-unified","true")
        active_arm=active_page.locator("#aiEnableMotor")
        expect(active_arm).to_be_checked(timeout=10000)
        active_page.locator("#aiManualDrivePad").focus()
        with active_page.expect_response(lambda r:r.request.method=="POST" and r.url.endswith("/api/control/manual"),timeout=10000) as manual_command:
            active_page.keyboard.press("ArrowUp")
        assert manual_command.value.ok,manual_command.value.status
        active_motor=runtime.status()["engine"]["motor"]
        assert any(abs(active_motor[k])>.001 for k in ("left_intended","right_intended")),active_motor
        classic_stop={"events":[]}
        def capture_classic_stop(route):
            event={"url_before_navigation":page.url}
            response=route.fetch()
            event["status"]=int(response.status)
            try:event["payload"]=response.json()
            except Exception as exc:event["json_error"]=str(exc)
            classic_stop["events"].append(event)
            route.fulfill(response=response)
        page.route("**/api/control/stop",capture_classic_stop)
        try:
            correction_link.click()
            page.wait_for_url(origin+"/ai-mode#aiCorrectionTab",timeout=15000)
        finally:
            page.unroute("**/api/control/stop",capture_classic_stop)
        events=[event for event in classic_stop["events"] if "/settings?layout=v17" in event.get("url_before_navigation","")]
        assert events,classic_stop
        stop_result=events[0].get("payload",{})
        assert events[0].get("status")==200 and stop_result.get("ok") is True,events[0]
        assert stop_result["motor"]["manual_lease_active"] is False,stop_result["motor"]
        assert all(abs(float(stop_result["motor"].get(k,1)))<=1e-6 for k in ("last_intended_left","last_intended_right","last_left","last_right")),stop_result["motor"]
        assert stop_result["ai"]["running"] is False and stop_result["ai"]["drive_output_enabled"] is False,stop_result["ai"]
        expect(active_arm).not_to_be_checked(timeout=10000)
        expect(page.locator("#aiCorrectionTab")).to_be_visible()
        expect(page.locator("#aiCorrectionTab")).to_have_attribute("aria-selected","true")
        expect(page.locator("#aiCorrectionTab")).to_be_focused()
        expect(page.locator("#aiCorrectionPane")).to_be_visible()
        expect(page.locator("#aiCorrectionPad")).to_be_visible()
        expect(page.locator("#aiEnableMotor")).not_to_be_checked()
        neutral()
        report["checks"].append({"case":"advanced_correction_classic_destination","stop_acknowledged":True,
            "active_virtual_output_stopped":True,"correction_tab_selected":True,
            "correction_controls_visible":True,"motor_authority":False})
        active_page.close()
        neutral();assert not errors,errors
    finally:
        if api.get(origin+"/api/recording/status").json()["recording"].get("active_session"):
            api.post(origin+"/api/recording/stop",data={})
        api.post(origin+"/api/control/stop",data={})
        current=api.get(origin+"/api/settings").json()["settings"]
        changes={}
        for group,key in (("manual_drive","speed"),("camera","live_preview_fps")):
            if current[group][key]!=before[group][key]:changes[group+"."+key]=before[group][key]
        if changes:
            r=api.post(origin+"/api/settings/apply",headers={"X-PiSD-Settings-Transaction":"1"},data={"expected":current,"changes":changes})
            assert r.ok,r.text()
        assert api.get(origin+"/api/settings").json()["settings"]==before
        ctx.close()
        report["page_errors"]=errors
        (output/"v17-m04-settings.json").write_text(json.dumps(report,indent=2))
