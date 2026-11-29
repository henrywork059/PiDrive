"""Real V17 browser authority scenarios on the existing Keras fixture.

All movement is virtual. Never save authority credentials in reports.
"""
import hashlib
import io
import zipfile
from PIL import Image
import json
import time
from pathlib import Path
from unittest.mock import patch
from playwright.sync_api import expect
from test_scenarios import wait, zero


def exercise_v17_ai(page, runtime, controller, origin, control_origin, evidence, revision):
    report={"revision":revision,"hardware_enabled":False,"cases":[],"screenshots":{},"errors":[]}
    target=Path(evidence)/"v17-m02-browser-authority.json"
    services=runtime._app.config["pisd_services"]
    ai,motor,camera=(services[k] for k in ("ai_drive","motor","camera"))
    def recording_status():
        r=page.request.get(origin+"/api/recording/status"); assert r.ok
        return r.json()["recording"]
    m03_sid=None
    assert motor.hardware_enabled is False
    arm=page.locator("#aiEnableMotor")
    pad=page.locator("#aiManualDrivePad")
    def record(name, **fields):
        report["cases"].append({"case":name,**fields})
        target.write_text(json.dumps(report,indent=2),encoding="utf-8")
    def shot(name):
        file=Path(evidence)/("v17-m02-"+name+".png")
        page.screenshot(path=str(file),full_page=True)
        report["screenshots"][file.name]=hashlib.sha256(file.read_bytes()).hexdigest()
    def arm_fresh():
        expect(arm).not_to_be_checked()
        arm.click()
        expect(arm).to_be_checked(timeout=10000)
        assert zero(runtime)
    def drive():
        arm_fresh()
        page.locator("#aiStartDrive").click()
        wait(lambda: ai.status()["drive_output_enabled"] and not zero(runtime))
        return ai.status()["last_raw_prediction"]
    def stop_all():
        page.locator("#aiStopAll").click()
        wait(lambda: not ai.status()["running"] and zero(runtime))
        expect(arm).not_to_be_checked()
    def quiet():
        # More than one configured manual lease timeout; no hidden auto-start.
        page.wait_for_timeout(int((motor.manual_command_timeout_s+.35)*1000))
        assert zero(runtime) and not ai.status()["drive_output_enabled"]
    try:
        page.goto(origin+"/drive?mode=ai",wait_until="domcontentloaded")
        expect(page.locator("body")).to_have_attribute("data-pisd-v17-ready","true")
        expect(arm).not_to_be_checked()
        assert zero(runtime)
        page.locator("#aiLive").click()
        expect(page.locator("#aiPreviewFrame")).to_have_attribute("data-preview-mode","live")
        # DC1 moves the already-selected Manual pad into the shared shell.
        # The legacy tab controls remain hidden in the retained controller markup.
        expect(pad).to_be_visible()
        # Begin capture before explicit AI authority, keep one session through takeover.
        expect(page.locator("#aiRecordingState")).to_have_attribute("data-v17-capture-state","off")
        page.locator("#aiRecordToggle").click()
        expect(page.locator("#aiRecordingState")).to_have_attribute("data-v17-capture-state","active",timeout=15000)
        m03_sid=recording_status()["active_session"]["session_id"]
        raw=drive()
        assert abs(raw["throttle"]-.8)<1e-4,raw
        wait(lambda: recording_status()["last_saved_record"].get("motor_state",{}).get("last_command",{}).get("control_source")=="ai")
        shot("ai-drive")
        # Real independent guide toggles while the model and virtual
        # motor command are both active. Check actual rendered paths.
        raw_guide=page.locator(".v17-ai-raw-guide")
        actual_guide=page.locator("#aiOverlayPathSvg")
        expect(raw_guide).to_be_visible(timeout=10000)
        expect(actual_guide).not_to_have_attribute("visibility","hidden")
        center=raw_guide.locator('[data-part="centerPath"]').get_attribute("d")
        actual_center=page.locator("#aiOverlayPath").get_attribute("d")
        assert center and actual_center and center!=actual_center
        raw_toggle=page.get_by_role("button",name="AI guide: On")
        raw_toggle.click();expect(raw_guide).to_be_hidden()
        expect(actual_guide).not_to_have_attribute("visibility","hidden")
        page.get_by_role("button",name="AI guide: Off").click()
        expect(raw_guide).to_be_visible()
        page.locator("#aiOverlayToggle").click()
        expect(page.locator("#aiOverlayToggle")).to_have_attribute("aria-pressed","false")
        expect(raw_guide).to_be_visible()
        # Existing overlay opacity animates for 140ms. Assert settled
        # visibility rather than sampling the first animation frame.
        page.wait_for_function("Number(getComputedStyle(document.querySelector('#aiOverlayPathSvg').closest('.mdrv-drive-overlay')).opacity)<.01",timeout=3000)
        expect(raw_guide).to_be_visible()
        page.locator("#aiOverlayToggle").click()
        expect(page.locator("#aiOverlayToggle")).to_have_attribute("aria-pressed","true")
        page.wait_for_function("Number(getComputedStyle(document.querySelector('#aiOverlayPathSvg').closest('.mdrv-drive-overlay')).opacity)>.99",timeout=3000)
        expect(raw_guide).to_be_visible()
        expect(page.locator("#aiOverlayCurveLabel")).to_have_text("Confirmed command, not measured motion")
        page.evaluate("window.scrollTo(0,0)")
        shot("m07-dual-guide")
        record("m07_independent_guides",raw_center=center,actual_center=actual_center,independent_toggles=True,source_label=page.locator("#aiOverlayCurveLabel").inner_text())
        # Actual keyboard takeover request must stop AI, but not apply itself.
        pad.focus()
        with page.expect_response(lambda r:r.request.method=="POST" and r.url.endswith("/api/control/manual")) as refused:
            page.keyboard.down("ArrowUp")
        assert refused.value.status==409,refused.value.status
        expect(arm).not_to_be_checked()
        wait(lambda: zero(runtime) and not ai.status()["drive_output_enabled"])
        expect(page.locator("#aiRunMode")).not_to_have_text("drive",timeout=10000)
        # Capture only outcome and public virtual readback, not token/header.
        record("real_model_takeover",raw_prediction=raw,first_input_status=refused.value.status,
               neutral=zero(runtime),ai_mode=ai.status()["mode"])
        arm_fresh()
        pad.focus()
        page.keyboard.down("ArrowUp") # actual repeated down, no new press
        page.wait_for_timeout(350)
        assert zero(runtime)
        page.keyboard.up("ArrowUp")
        with page.expect_response(lambda r:r.request.method=="POST" and r.url.endswith("/api/control/manual")) as accepted:
            page.keyboard.press("ArrowUp")
        assert accepted.value.ok
        wait(lambda: not zero(runtime))
        snapshot=runtime.status()["engine"]["motor"]
        record("held_input_rejected_fresh_accepted",manual_status=accepted.value.status,
               virtual_output=[snapshot["left_intended"],snapshot["right_intended"]])
        wait(lambda: recording_status()["last_saved_record"].get("motor_state",{}).get("last_command",{}).get("control_source")=="manual")
        assert recording_status()["active_session"]["session_id"]==m03_sid
        shot("manual-takeover")
        # Settings pause while actual manual motion owns motors.
        page.locator("#aiWorkflowSettingsOpen").click()
        expect(page.locator("#aiWorkflowSettingsPopup")).to_be_visible(timeout=15000)
        expect(arm).not_to_be_checked()
        expect(arm).to_be_disabled()
        assert zero(runtime) and not ai.status()["running"]
        shot("settings-neutral")
        page.locator("#aiWorkflowSettingsClose").click()
        expect(arm).to_be_enabled()
        quiet()
        record("settings_pause",neutral=True,auto_resume=False)
        wait(lambda: recording_status()["last_saved_record"].get("motor_state",{}).get("last_command",{}).get("control_source")=="stopped")
        assert recording_status()["active_session"]["session_id"]==m03_sid
        page.locator("#aiRecordToggle").click()
        expect(page.locator("#aiRecordingState")).to_have_attribute("data-v17-capture-state","off",timeout=15000)
        assert not recording_status()["active_session"]
        items=page.request.get(origin+"/api/recording/items").json()["collections"]["recordings"]
        item=next(x for x in items if x["id"].endswith(m03_sid))
        download=page.request.get(origin+"/api/recording/download.zip",params={"kind":"recording","id":item["id"]})
        assert download.ok
        data=download.body(); dest=Path(evidence)/"v17-m03-active-ai-recording.zip"; dest.write_bytes(data)
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            assert z.testzip() is None
            manifest=json.loads(z.read(next(n for n in z.namelist() if n.endswith("/manifest.json"))))
            rn=next(n for n in z.namelist() if n.endswith("/records.jsonl")); prefix=rn.rsplit("/",1)[0]
            records=[json.loads(x) for x in z.read(rn).splitlines()]
            labels=[json.loads(x) for x in z.read(prefix+"/labels.jsonl").splitlines()]
            assert len(records)==len(labels)==manifest["frame_count"] and not manifest["running"]
            sources=set()
            for row,label in zip(records,labels):
                cmd=row["motor_state"]["last_command"]
                sources.add(cmd.get("control_source"))
                assert label["control_label_source"]=="manual_command"
                assert (label["steering"],label["throttle"])==(cmd.get("steering",0),cmd.get("throttle",0))
                assert row["session_id"]==m03_sid and label["session_id"]==m03_sid
                with Image.open(io.BytesIO(z.read(prefix+"/"+label["frame"]))) as im: im.verify()
            assert {"ai","manual","stopped"}<=sources,sources
            assert any(r["ai_output"].get("raw",{}).get("throttle",0)>.7 for r in records)
        (Path(evidence)/"v17-m03-active-ai.json").write_text(json.dumps({"revision":revision,"hardware_enabled":False,"session_id":m03_sid,"frames":len(labels),"sources":sorted(str(x) for x in sources),"zip_sha256":hashlib.sha256(data).hexdigest(),"zip_file":dest.name},indent=2),encoding="utf-8")
        m03_sid=None
        # Hold a real browser motion HTTP request until STOP revokes its token.
        arm_fresh()
        delayed=[]
        def hold(route):
            delayed.append(route)
        page.route("**/api/control/manual",hold)
        pad.focus()
        page.keyboard.press("ArrowUp")
        for _ in range(50):
            if delayed: break
            page.wait_for_timeout(50)
        assert len(delayed)==1
        stop_all()
        result=delayed[0].fetch()
        assert result.status==409,result.status
        delayed[0].fulfill(response=result)
        page.unroute("**/api/control/manual",hold)
        quiet()
        record("delayed_real_request",status=result.status,neutral=True)
        # Real worker camera stall and explicit rearm; no auto restart.
        drive()
        assert controller.post("/api/scenarios/camera-fault",base_url=control_origin,json={"active":True}).status_code==200
        wait(lambda: ai.status()["camera_frame_fault_latched"] and zero(runtime) and not ai.status()["running"])
        expect(arm).not_to_be_checked(timeout=10000)
        shot("camera-fault")
        assert controller.post("/api/scenarios/camera-fault",base_url=control_origin,json={"active":False}).status_code==200
        seq=camera.get_jpeg_frame_info()[1]
        wait(lambda: camera.get_jpeg_frame_info()[1]>seq)
        assert ai.status()["camera_frame_fault_latched"]
        arm.click()
        expect(arm).to_be_enabled(timeout=10000)
        expect(arm).not_to_be_checked()
        assert zero(runtime)
        page.once("dialog",lambda dialog:dialog.accept())
        page.locator("#aiSafetyRearm").click()
        wait(lambda: not ai.status()["camera_frame_fault_latched"])
        quiet()
        record("camera_fault_explicit_recovery",latched_before_rearm=True,neutral=True,auto_resume=False)
        # Inject actual model inference exception into running real worker.
        drive()
        with patch.object(ai,"_predict_from_jpeg",side_effect=RuntimeError("V17 test inference fault")):
            wait(lambda: not ai.status()["running"] and zero(runtime))
            expect(arm).not_to_be_checked(timeout=10000)
        quiet()
        record("model_worker_fault",neutral=True,authority_revoked=True)
        drive()
        stop_all()
        quiet()
        shot("explicit-restart-stop")
        record("fresh_restart",neutral_after_stop=True)
    except Exception as exc:
        report["errors"].append(str(exc))
        raise
    finally:
        # Existing server STOP and restoration, including exceptional exit.
        controller.post("/api/scenarios/camera-fault",base_url=control_origin,json={"active":False})
        page.request.post(origin+"/api/control/stop",data={})
        if m03_sid is not None: page.request.post(origin+"/api/recording/stop",data={})
        target.write_text(json.dumps(report,indent=2),encoding="utf-8")
