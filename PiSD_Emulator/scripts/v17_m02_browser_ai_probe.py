"""Real V17 browser authority scenarios on the existing Keras fixture.

All movement is virtual. Never save authority credentials in reports.
"""
import hashlib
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
        page.locator("#aiManualDriveTab").click()
        raw=drive()
        assert abs(raw["throttle"]-.8)<1e-4,raw
        shot("ai-drive")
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
        target.write_text(json.dumps(report,indent=2),encoding="utf-8")
