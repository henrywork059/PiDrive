"""Real V17 browser authority scenarios on the existing Keras fixture.

All movement is virtual. Never save authority credentials in reports.
"""
import hashlib
import io
import zipfile
from PIL import Image
import json
import time
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch
from playwright.sync_api import expect
from test_scenarios import wait, zero


def wait_for_route_callbacks(page, routes, expected=1, timeout_s=1.0):
    """Pump Playwright until its synchronous route handlers record requests."""
    deadline=time.monotonic()+timeout_s
    while len(routes)<expected and time.monotonic()<deadline:
        page.wait_for_timeout(10)
    assert len(routes)==expected,routes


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
        expect(page.locator("#v17AIPrimaryAction")).to_have_text("Start AI drive",timeout=10000)
        page.locator("#v17AIPrimaryAction").click()
        wait(lambda: ai.status()["drive_output_enabled"] and not zero(runtime))
        expect(page.locator("#v17AIPrimaryAction")).to_have_text("Stop AI")
        return ai.status()["last_raw_prediction"]
    def stop_all():
        page.locator("#aiStopAll").click()
        wait(lambda: not ai.status()["running"] and zero(runtime))
        expect(arm).not_to_be_checked()
    def quiet():
        # More than one configured manual lease timeout; no hidden auto-start.
        page.wait_for_timeout(int((motor.manual_command_timeout_s+.35)*1000))
        assert zero(runtime) and not ai.status()["drive_output_enabled"]
    def wait_for_fresh_frame(after_seq):
        wait(lambda: camera.get_jpeg_frame_info()[1]>after_seq)
        camera_state=camera.status()
        assert camera_state["running"] is True,camera_state
        frame_at=datetime.fromisoformat(camera_state["last_frame_at"])
        if frame_at.tzinfo is None:
            frame_at=frame_at.replace(tzinfo=timezone.utc)
        frame_age=max(0.0,(datetime.now(timezone.utc)-frame_at.astimezone(timezone.utc)).total_seconds())
        timeout=float(ai.status()["camera_frame_timeout_s"])
        assert frame_age<=timeout,{"frame_age_s":frame_age,"timeout_s":timeout,"camera":camera_state}
    try:
        page.goto(origin+"/drive?mode=ai",wait_until="domcontentloaded")
        expect(page.locator("body")).to_have_attribute("data-pisd-v17-ready","true")
        expect(arm).not_to_be_checked()
        assert zero(runtime)
        page.locator("#aiLive").click()
        expect(page.locator("#aiPreviewFrame")).to_have_attribute("data-preview-mode","live")
        expect(pad).to_be_visible()
        primary=page.locator("#v17AIPrimaryAction")
        expect(primary).to_have_text("Start AI preview",timeout=10000)
        # No-consent preview start is fenced too. Hold both the config write
        # and AI STOP response; control STOP must complete and confirm neutral
        # while the AI response remains pending, then config release must not
        # produce a late preview start.
        held_preview_config=[]
        held_preview_ai_stops=[]
        preview_start_requests=[]
        preview_stop_paths=[]
        preview_control_acks=[]
        def hold_preview_config(route): held_preview_config.append(route)
        def hold_preview_ai_stop(route): held_preview_ai_stops.append(route)
        def capture_preview_control_stop(route):
            response=route.fetch()
            event={"status":int(response.status),"payload":response.json(),
                   "config_still_pending":bool(held_preview_config),
                   "request_body":route.request.post_data_json}
            preview_control_acks.append(event)
            route.fulfill(response=response)
        def observe_preview_starts_and_stops(request):
            if request.method!="POST": return
            if request.url.endswith("/api/ai/start"):
                preview_start_requests.append(request.url)
            elif request.url.endswith("/api/ai/stop"):
                preview_stop_paths.append("/api/ai/stop")
            elif request.url.endswith("/api/control/stop"):
                preview_stop_paths.append("/api/control/stop")
        page.route("**/api/ai/config",hold_preview_config)
        page.route("**/api/ai/stop",hold_preview_ai_stop)
        page.route("**/api/control/stop",capture_preview_control_stop)
        page.on("request",observe_preview_starts_and_stops)
        with page.expect_request(lambda request:request.method=="POST" and request.url.endswith("/api/ai/config"),timeout=10000):
            primary.click()
        wait_for_route_callbacks(page,held_preview_config)
        assert len(held_preview_config)==1 and not arm.is_checked()
        page.evaluate("document.activeElement?.blur()")
        with page.expect_response(lambda response:response.request.method=="POST" and response.url.endswith("/api/control/stop"),timeout=10000) as preview_control_stop:
            page.keyboard.press("Space")
        assert len(held_preview_ai_stops)==1,held_preview_ai_stops
        assert len(preview_stop_paths)==2 and preview_stop_paths.count("/api/ai/stop")==1 and preview_stop_paths.count("/api/control/stop")==1,preview_stop_paths
        assert len(preview_control_acks)==1,preview_control_acks
        preview_ack=preview_control_acks[0]
        assert preview_ack["config_still_pending"] and preview_ack["status"]==200,preview_ack
        assert preview_ack["request_body"]=={"reason":"space-global-stop","keep_ai_preview":False},preview_ack
        preview_payload=preview_control_stop.value.json()
        assert preview_payload.get("ok") is True and preview_payload["ai"]["running"] is False
        assert preview_payload["ai"]["drive_output_enabled"] is False
        assert preview_payload["motor"]["manual_lease_active"] is False
        assert all(abs(float(preview_payload["motor"].get(key,1)))<=1e-6
                   for key in ("last_intended_left","last_intended_right","last_left","last_right"))
        expect(page.locator("body")).to_have_attribute("data-pisd-v17-transition","pending")
        assert zero(runtime) and not ai.status()["running"] and not ai.status()["drive_output_enabled"]
        held_preview_ai=held_preview_ai_stops.pop()
        held_preview_ai_response=held_preview_ai.fetch()
        held_preview_ai_payload=held_preview_ai_response.json()
        assert held_preview_ai_response.status==200 and held_preview_ai_payload.get("ok") is True,held_preview_ai_payload
        assert held_preview_ai_payload["ai"]["running"] is False and held_preview_ai_payload["ai"]["drive_output_enabled"] is False
        with page.expect_response(lambda response:response.request.method=="POST" and response.url.endswith("/api/ai/stop"),timeout=10000) as preview_ai_stop:
            held_preview_ai.fulfill(response=held_preview_ai_response)
        assert preview_ai_stop.value.status==200
        expect(page.locator("body")).to_have_attribute("data-pisd-v17-transition","confirmed")
        preview_config=held_preview_config.pop()
        preview_config_response=preview_config.fetch()
        preview_config.fulfill(response=preview_config_response)
        page.unroute("**/api/ai/config",hold_preview_config)
        page.unroute("**/api/ai/stop",hold_preview_ai_stop)
        page.unroute("**/api/control/stop",capture_preview_control_stop)
        page.remove_listener("request",observe_preview_starts_and_stops)
        page.wait_for_timeout(250)
        assert preview_config_response.status==200 and preview_start_requests==[],preview_start_requests
        assert zero(runtime) and not ai.status()["running"] and not ai.status()["drive_output_enabled"]
        expect(primary).to_have_text("Start AI preview")
        record("space_stop_during_preview_config_save",ai_stop_status=preview_ai_stop.value.status,
               control_stop_status=preview_control_stop.value.status,config_status=preview_config_response.status,
               start_requests=0,backend_idle=True,neutral=True,auto_start_cancelled=True,consent_unchecked=True)
        arm_fresh()
        expect(primary).to_have_text("Start AI drive",timeout=10000)
        # Hold the config write after the contextual start action begins.
        # Space STOP must advance the V17 transition generation; releasing
        # config afterward must not allow the queued AI start to reach server.
        held_config=[]
        start_requests=[]
        space_stop_paths=[]
        def hold_config(route):
            held_config.append(route)
        def observe_start(request):
            if request.method=="POST" and request.url.endswith("/api/ai/start"):
                start_requests.append(request.url)
            if request.method=="POST" and request.url.endswith("/api/ai/stop"):
                space_stop_paths.append("/api/ai/stop")
            elif request.method=="POST" and request.url.endswith("/api/control/stop"):
                space_stop_paths.append("/api/control/stop")
        space_stop_acks=[]
        held_ai_stops=[]
        def hold_ai_stop(route):
            held_ai_stops.append(route)
        def capture_space_stop(route):
            response=route.fetch()
            event={"status":int(response.status),"payload":response.json(),
                   "config_still_pending":bool(held_config),"request_body":route.request.post_data_json}
            space_stop_acks.append(event)
            route.fulfill(response=response)
        page.route("**/api/ai/config",hold_config)
        page.route("**/api/ai/stop",hold_ai_stop)
        page.route("**/api/control/stop",capture_space_stop)
        page.on("request",observe_start)
        with page.expect_request(lambda request:request.method=="POST" and request.url.endswith("/api/ai/config"),timeout=10000):
            primary.click()
        wait_for_route_callbacks(page,held_config)
        assert len(held_config)==1,held_config
        page.evaluate("document.activeElement?.blur()")
        with page.expect_response(lambda response:response.request.method=="POST" and response.url.endswith("/api/control/stop"),timeout=10000) as captured_stop:
            page.keyboard.press("Space")
        assert len(held_ai_stops)==1,held_ai_stops
        stop_response=captured_stop.value
        stop_ack={"status":int(stop_response.status),"payload":stop_response.json(),
                  "config_still_pending":bool(held_config)}
        assert len(space_stop_acks)==1,space_stop_acks
        assert space_stop_acks[0]["status"]==stop_ack["status"]
        assert space_stop_acks[0]["payload"]["ok"] is True
        assert space_stop_acks[0]["request_body"]=={"reason":"space-global-stop","keep_ai_preview":False}
        assert len(space_stop_paths)==2 and space_stop_paths.count("/api/ai/stop")==1 and space_stop_paths.count("/api/control/stop")==1,space_stop_paths
        assert stop_ack["config_still_pending"],stop_ack
        assert stop_ack["status"]==200 and stop_ack["payload"].get("ok") is True,stop_ack
        assert stop_ack["payload"]["ai"]["running"] is False
        assert stop_ack["payload"]["ai"]["drive_output_enabled"] is False
        assert stop_ack["payload"]["motor"]["manual_lease_active"] is False
        assert all(abs(float(stop_ack["payload"]["motor"].get(key,1)))<=1e-6
                   for key in ("last_intended_left","last_intended_right","last_left","last_right"))
        assert page.locator("body").get_attribute("data-pisd-v17-transition")=="pending"
        assert zero(runtime) and not ai.status()["running"] and not ai.status()["drive_output_enabled"]
        ai_route=held_ai_stops.pop()
        ai_response=ai_route.fetch()
        ai_stop_payload=ai_response.json()
        assert ai_response.status==200 and ai_stop_payload.get("ok") is True,ai_stop_payload
        assert ai_stop_payload["ai"]["running"] is False and ai_stop_payload["ai"]["drive_output_enabled"] is False
        with page.expect_response(lambda response:response.request.method=="POST" and response.url.endswith("/api/ai/stop"),timeout=10000) as captured_ai_stop:
            ai_route.fulfill(response=ai_response)
        assert captured_ai_stop.value.status==200
        wait(lambda: page.locator("body").get_attribute("data-pisd-v17-transition")=="confirmed")
        assert zero(runtime) and not ai.status()["running"] and not ai.status()["drive_output_enabled"]
        config_route=held_config.pop()
        config_response=config_route.fetch()
        config_route.fulfill(response=config_response)
        page.unroute("**/api/ai/config",hold_config)
        assert config_response.status==200,config_response.status
        page.wait_for_timeout(250)
        assert start_requests==[],start_requests
        assert zero(runtime) and not ai.status()["running"] and not ai.status()["drive_output_enabled"]
        expect(primary).to_have_text("Start AI preview")
        page.unroute("**/api/ai/stop",hold_ai_stop)
        page.unroute("**/api/control/stop",capture_space_stop)
        record("space_stop_during_drive_config_save",ai_stop_status=captured_ai_stop.value.status,
               control_stop_status=stop_ack["status"],stop_during_pending_config=True,
               config_status=config_response.status,start_requests=0,
               backend_idle=True,neutral=True,auto_start_cancelled=True)
        def rejected_stop(route):
            failed_stop_calls.append(route.request.url)
            route.fulfill(status=503,content_type="application/json",body='{"ok":false,"message":"simulated STOP refusal"}')
        def lost_stop(route):
            failed_stop_calls.append(route.request.url)
            route.abort("failed")
        failed_stop_calls=[]
        space_ai_acks=[]
        def capture_ai_ack(route):
            response=route.fetch()
            event={"status":int(response.status),"payload":response.json()}
            space_ai_acks.append(event)
            route.fulfill(response=response)
        def capture_control_ack(route):
            response=route.fetch()
            event={"status":int(response.status),"payload":response.json()}
            space_stop_acks.append(event)
            route.fulfill(response=response)
        failure_cases=(
            ("space_stop_refused","/api/control/stop",rejected_stop),
            ("space_stop_feedback_lost","/api/control/stop",lost_stop),
            ("space_ai_stop_refused","/api/ai/stop",rejected_stop),
            ("space_ai_stop_feedback_lost","/api/ai/stop",lost_stop),
        )
        for name,failed_endpoint,stop_handler in failure_cases:
            held_config=[]
            page.wait_for_timeout(350) # exceed the intentional global STOP de-duplication window
            arm_fresh()
            expect(primary).to_have_text("Start AI drive",timeout=10000)
            starts_before=len(start_requests)
            space_stop_paths.clear()
            space_stop_acks.clear()
            space_ai_acks.clear()
            failed_stop_calls.clear()
            page.route("**/api/ai/config",lambda route:held_config.append(route))
            if failed_endpoint=="/api/control/stop":
                page.route("**/api/control/stop",stop_handler)
                page.route("**/api/ai/stop",capture_ai_ack)
            else:
                page.route("**/api/ai/stop",stop_handler)
                page.route("**/api/control/stop",capture_control_ack)
            with page.expect_request(lambda request:request.method=="POST" and request.url.endswith("/api/ai/config"),timeout=10000):
                primary.click()
            wait_for_route_callbacks(page,held_config)
            assert len(held_config)==1,held_config
            page.evaluate("document.activeElement?.blur()")
            page.keyboard.press("Space")
            expect(page.locator("body")).to_have_attribute("data-pisd-v17-transition","failed",timeout=10000)
            assert len(space_stop_paths)==2 and space_stop_paths.count("/api/ai/stop")==1 and space_stop_paths.count("/api/control/stop")==1,space_stop_paths
            if failed_endpoint=="/api/ai/stop":
                assert len(failed_stop_calls)==1 and failed_stop_calls[0].endswith(failed_endpoint),failed_stop_calls
                assert len(space_stop_acks)==1,space_stop_acks
                control_ack=space_stop_acks[0]
                assert control_ack["status"]==200 and control_ack["payload"].get("ok") is True,control_ack
                assert control_ack["payload"]["ai"]["running"] is False and control_ack["payload"]["ai"]["drive_output_enabled"] is False
                assert control_ack["payload"]["motor"]["manual_lease_active"] is False
                assert all(abs(float(control_ack["payload"]["motor"].get(key,1)))<=1e-6
                           for key in ("last_intended_left","last_intended_right","last_left","last_right"))
            else:
                assert len(failed_stop_calls)==1 and failed_stop_calls[0].endswith(failed_endpoint),failed_stop_calls
                assert len(space_ai_acks)==1,space_ai_acks
                ai_ack=space_ai_acks[0]
                assert ai_ack["status"]==200 and ai_ack["payload"].get("ok") is True,ai_ack
                assert ai_ack["payload"]["ai"]["running"] is False
                assert ai_ack["payload"]["ai"]["drive_output_enabled"] is False
            assert zero(runtime) and not ai.status()["running"] and not ai.status()["drive_output_enabled"]
            config_route=held_config.pop()
            config_response=config_route.fetch()
            config_route.fulfill(response=config_response)
            page.unroute("**/api/ai/config")
            if failed_endpoint=="/api/control/stop":
                page.unroute("**/api/control/stop",stop_handler)
                page.unroute("**/api/ai/stop",capture_ai_ack)
            else:
                page.unroute("**/api/ai/stop",stop_handler)
                page.unroute("**/api/control/stop",capture_control_ack)
            page.wait_for_timeout(250)
            assert len(start_requests)==starts_before,{"before":starts_before,"after":start_requests}
            expect(primary).to_be_disabled()
            assert zero(runtime) and not ai.status()["running"] and not ai.status()["drive_output_enabled"]
            record(name,start_requests=0,transition="failed",start_disabled=True,backend_idle=True,neutral=True)
            page.wait_for_timeout(350)
            page.evaluate("document.activeElement?.blur()")
            with page.expect_response(lambda response:response.request.method=="POST" and response.url.endswith("/api/ai/stop"),timeout=10000) as recovery_ai_stop:
                with page.expect_response(lambda response:response.request.method=="POST" and response.url.endswith("/api/control/stop"),timeout=10000) as recovery_stop:
                    page.keyboard.press("Space")
            recovery_ai_payload=recovery_ai_stop.value.json()
            assert recovery_ai_stop.value.status==200 and recovery_ai_payload.get("ok") is True,recovery_ai_payload
            assert recovery_ai_payload["ai"]["running"] is False and recovery_ai_payload["ai"]["drive_output_enabled"] is False
            recovery_payload=recovery_stop.value.json()
            assert recovery_stop.value.status==200 and recovery_payload.get("ok") is True,recovery_payload
            assert recovery_payload["ai"]["running"] is False and recovery_payload["ai"]["drive_output_enabled"] is False
            assert recovery_payload["motor"]["manual_lease_active"] is False
            assert all(abs(float(recovery_payload["motor"].get(key,1)))<=1e-6
                       for key in ("last_intended_left","last_intended_right","last_left","last_right"))
            expect(page.locator("body")).to_have_attribute("data-pisd-v17-transition","confirmed")
            expect(arm).not_to_be_checked()
            expect(primary).to_be_enabled(timeout=10000)
            assert zero(runtime)
            record(name+"_explicit_recovery",stop_status=recovery_stop.value.status,neutral=True,
                   ai_stop_status=recovery_ai_stop.value.status,action_enabled_after_ack=True,consent_unchecked=True)
        page.remove_listener("request",observe_start)
        if page.locator("#aiPreviewFrame").get_attribute("data-preview-mode")!="live":
            page.locator("#aiLive").click()
            expect(page.locator("#aiPreviewFrame")).to_have_attribute("data-preview-mode","live")
        expect(pad).to_be_visible()
        expect(primary).to_have_text("Start AI preview",timeout=10000)
        primary.click()
        wait(lambda: ai.status()["running"] and ai.status()["mode"]=="preview" and not ai.status()["drive_output_enabled"] and zero(runtime))
        expect(primary).to_have_text("Stop AI")
        # Merged P2 behavior keeps explicit Manual consent available during a
        # healthy, unarmed preview; it never grants authority by itself.
        expect(arm).to_be_visible(timeout=10000)
        expect(arm).not_to_be_checked()
        assert zero(runtime)
        shot("ai-preview-manual-consent")
        primary.click()
        wait(lambda: not ai.status()["running"] and zero(runtime))
        expect(primary).to_have_text("Start AI preview",timeout=10000)
        record("contextual_preview_start_stop",preview_only=True,neutral=True)
        # Begin capture before explicit AI authority, keep one session through takeover.
        expect(page.locator("#aiRecordingState")).to_have_attribute("data-v17-capture-state","off")
        page.locator("#aiRecordToggle").click()
        expect(page.locator("#aiRecordingState")).to_have_attribute("data-v17-capture-state","active",timeout=15000)
        m03_sid=recording_status()["active_session"]["session_id"]
        raw=drive()
        expect(arm).to_be_hidden()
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
        raw_toggle=page.locator(".v17-ai-guide-toggle")
        expect(raw_toggle).to_have_attribute("aria-pressed","true")
        raw_toggle.click();expect(raw_guide).to_be_hidden()
        expect(raw_toggle).to_have_attribute("aria-pressed","false")
        expect(actual_guide).not_to_have_attribute("visibility","hidden")
        raw_toggle.click()
        expect(raw_guide).to_be_visible()
        expect(raw_toggle).to_have_attribute("aria-pressed","true")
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
        with page.expect_response(lambda response:response.request.method=="POST" and response.url.endswith("/api/ai/stop"),timeout=10000) as contextual_stop_response:
            primary.click()
        contextual_stop=contextual_stop_response.value.json()
        assert contextual_stop_response.value.status==200 and contextual_stop.get("ok") is True,contextual_stop
        assert contextual_stop["ai"]["running"] is False
        assert contextual_stop["ai"]["drive_output_enabled"] is False
        wait(lambda: not ai.status()["running"] and not ai.status()["drive_output_enabled"] and zero(runtime))
        expect(arm).not_to_be_checked()
        expect(primary).to_have_text("Start AI preview")
        stopped_readback=page.request.get(origin+"/api/ai/status")
        assert stopped_readback.ok,stopped_readback.status
        stopped_ai=stopped_readback.json()["ai"]
        assert stopped_ai["running"] is False and stopped_ai["drive_output_enabled"] is False,stopped_ai
        assert zero(runtime)
        record("contextual_drive_stop",backend_idle=True,drive_output_enabled=False,neutral=True)
        raw=drive()
        assert abs(raw["throttle"]-.8)<1e-4,raw
        wait(lambda: not zero(runtime) and ai.status()["drive_output_enabled"])
        # Actual keyboard takeover request must revoke AI drive, but not apply itself.
        pad.focus()
        with page.expect_response(lambda r:r.request.method=="POST" and r.url.endswith("/api/control/manual")) as refused:
            page.keyboard.down("ArrowUp")
        assert refused.value.status==409,refused.value.status
        expect(arm).not_to_be_checked()
        wait(lambda: zero(runtime) and not ai.status()["drive_output_enabled"])
        # DC1 removes the legacy AI mode label from the shared shell. Manual
        # takeover refusal revokes drive authority but keeps inference in preview.
        refusal_status=page.locator("#v17ModeNav [role=status]")
        expect(refusal_status).to_be_visible()
        expect(refusal_status).to_contain_text("reconfirm before driving",timeout=10000)
        ai_readback=page.request.get(origin+"/api/ai/status")
        assert ai_readback.ok,ai_readback.status
        ai_state=ai_readback.json()["ai"]
        assert ai_state["mode"]=="preview" and ai_state["running"] is True,ai_state
        assert ai_state["drive_output_enabled"] is False,ai_state
        assert zero(runtime)
        # Capture only outcome and public virtual readback, not token/header.
        record("real_model_takeover",raw_prediction=raw,first_input_status=refused.value.status,
               neutral=zero(runtime),ai_mode=ai.status()["mode"])
        # Preview mode is unarmed: keep explicit consent available so the
        # operator can request manual authority while visual inference stays
        # active. This claim alone must leave motor output neutral.
        expect(arm).to_be_visible(timeout=10000)
        expect(arm).not_to_be_checked()
        arm_fresh()
        assert ai.status()["mode"]=="preview" and ai.status()["running"] is True
        pad.focus()
        page.keyboard.down("ArrowUp") # actual repeated down, no new press
        page.wait_for_timeout(350)
        assert zero(runtime)
        page.keyboard.up("ArrowUp")
        with page.expect_response(lambda r:r.request.method=="POST" and r.url.endswith("/api/control/manual")) as accepted:
            page.keyboard.press("ArrowUp")
        assert accepted.value.ok
        wait(lambda: not zero(runtime))
        manual_preview_status=ai.status()
        assert manual_preview_status["mode"]=="preview" and manual_preview_status["running"] is True,manual_preview_status
        assert manual_preview_status["drive_output_enabled"] is False,manual_preview_status
        snapshot=runtime.status()["engine"]["motor"]
        record("held_input_rejected_fresh_accepted",manual_status=accepted.value.status,
               virtual_output=[snapshot["left_intended"],snapshot["right_intended"]],ai_preview_preserved=True,
               ai_drive_output_enabled=manual_preview_status["drive_output_enabled"])
        wait(lambda: recording_status()["last_saved_record"].get("motor_state",{}).get("last_command",{}).get("control_source")=="manual")
        assert recording_status()["active_session"]["session_id"]==m03_sid
        shot("manual-takeover")
        # Settings navigation uses the shared shell's guarded STOP transition.
        settings_link=page.locator("a.v17-settings-link")
        expect(settings_link).to_be_visible()
        stop_capture={"events":[],"held":[]}
        settings_space_stop_paths=[]
        def observe_settings_space_stops(request):
            if request.method=="POST" and request.url.endswith("/api/ai/stop"):
                settings_space_stop_paths.append("/api/ai/stop")
            elif request.method=="POST" and request.url.endswith("/api/control/stop"):
                settings_space_stop_paths.append("/api/control/stop")
        def capture_settings_stop(route):
            event={"url_before_navigation":page.url}
            if not stop_capture["held"]:
                # Hold the guarded Settings transition's first STOP. Space
                # must issue an independent emergency STOP while switching.
                stop_capture["held"].append((route,event))
                return
            response=route.fetch()
            event["status"]=int(response.status)
            try:
                event["payload"]=response.json()
            except Exception as exc:
                event["json_error"]=str(exc)
            stop_capture["events"].append(event)
            route.fulfill(response=response)
        manual_requests=[]
        def observe_manual_request(request):
            if request.method=="POST" and request.url.endswith("/api/control/manual"):
                manual_requests.append(request.url)
        page.on("request",observe_manual_request)
        page.on("request",observe_settings_space_stops)
        page.route("**/api/control/stop",capture_settings_stop)
        try:
            with page.expect_request(lambda request:request.method=="POST" and request.url.endswith("/api/control/stop"),timeout=10000):
                settings_link.click()
            wait_for_route_callbacks(page,stop_capture["held"])
            expect(page.locator("body")).to_have_attribute("data-pisd-v17-transition","pending")
            assert len(stop_capture["held"])==1,stop_capture
            assert page.url.endswith("/drive?mode=ai") and not zero(runtime)
            page.evaluate("document.activeElement?.blur()")
            stop_paths_before_space=len(settings_space_stop_paths)
            with page.expect_response(lambda response:response.request.method=="POST" and response.url.endswith("/api/ai/stop"),timeout=10000) as emergency_ai_stop:
                with page.expect_response(lambda response:response.request.method=="POST" and response.url.endswith("/api/control/stop"),timeout=10000) as emergency_stop:
                    page.keyboard.press("Space")
            ai_payload=emergency_ai_stop.value.json()
            assert emergency_ai_stop.value.status==200 and ai_payload.get("ok") is True,ai_payload
            assert ai_payload["ai"]["running"] is False and ai_payload["ai"]["drive_output_enabled"] is False
            emergency_payload=emergency_stop.value.json()
            assert emergency_stop.value.status==200 and emergency_payload.get("ok") is True,emergency_payload
            space_paths=settings_space_stop_paths[stop_paths_before_space:]
            assert len(space_paths)==2 and space_paths.count("/api/ai/stop")==1 and space_paths.count("/api/control/stop")==1,space_paths
            assert emergency_payload["ai"]["running"] is False and emergency_payload["ai"]["drive_output_enabled"] is False
            assert emergency_payload["motor"]["manual_lease_active"] is False
            assert all(abs(float(emergency_payload["motor"].get(key,1)))<=1e-6
                       for key in ("last_intended_left","last_intended_right","last_left","last_right"))
            assert len(stop_capture["events"])==1,stop_capture
            assert stop_capture["events"][0]["status"]==200
            assert zero(runtime) and not ai.status()["running"] and not ai.status()["drive_output_enabled"]
            held_route,held_event=stop_capture["held"].pop()
            held_response=held_route.fetch()
            held_event["status"]=int(held_response.status)
            held_event["payload"]=held_response.json()
            stop_capture["events"].append(held_event)
            held_route.fulfill(response=held_response)
            page.wait_for_url("**/settings?layout=v17&return=ai")
            expect(page.locator("body.v17-settings-page")).to_be_visible()
            expect(page.locator("#v17SettingsStatus")).to_have_text("Saved settings loaded.",timeout=10000)
        finally:
            page.unroute("**/api/control/stop",capture_settings_stop)
            page.remove_listener("request",observe_manual_request)
            page.remove_listener("request",observe_settings_space_stops)
        assert manual_requests==[],manual_requests
        settings_stop_events=[event for event in stop_capture["events"]
                              if "/drive?mode=ai" in event.get("url_before_navigation","")]
        assert settings_stop_events,stop_capture
        for event in settings_stop_events:
            assert event.get("status")==200 and event.get("payload",{}).get("ok") is True,event
            stop_payload=event["payload"]
            assert stop_payload["motor"]["manual_lease_active"] is False,stop_payload["motor"]
            assert all(abs(float(stop_payload["motor"].get(k,1)))<=1e-6 for k in ("last_intended_left","last_intended_right","last_left","last_right")),stop_payload["motor"]
            assert stop_payload["ai"]["running"] is False and stop_payload["ai"]["drive_output_enabled"] is False,stop_payload["ai"]
        ai_readback=page.request.get(origin+"/api/ai/status")
        assert ai_readback.ok,ai_readback.status
        paused_ai=ai_readback.json()["ai"]
        assert paused_ai["running"] is False and paused_ai["drive_output_enabled"] is False,paused_ai
        assert zero(runtime)
        assert recording_status()["active_session"]["session_id"]==m03_sid
        shot("settings-neutral")
        page.locator("#v17SettingsBack").click()
        page.wait_for_url("**/drive?mode=ai")
        expect(page.locator("body")).to_have_attribute("data-pisd-v17","ai")
        expect(arm).not_to_be_checked()
        returned_ai=page.request.get(origin+"/api/ai/status")
        assert returned_ai.ok,returned_ai.status
        returned_state=returned_ai.json()["ai"]
        assert returned_state["running"] is False and returned_state["drive_output_enabled"] is False,returned_state
        assert zero(runtime)
        # Leaving the AI page for Settings interrupts its camera stream.
        # Resume live preview explicitly and verify advancing frames before
        # any later fresh drive consent; clear a latched camera fault only
        # after neutral output and a newly observed frame.
        frame_before=camera.get_jpeg_frame_info()[1]
        page.locator("#aiLive").click()
        wait_for_fresh_frame(frame_before)
        camera_rearmed=False
        if ai.status()["camera_frame_fault_latched"]:
            expect(page.locator("#aiSafetyRearm")).to_be_visible()
            assert zero(runtime)
            page.once("dialog",lambda dialog:dialog.accept())
            page.locator("#aiSafetyRearm").click()
            wait(lambda: not ai.status()["camera_frame_fault_latched"])
            camera_rearmed=True
        expect(arm).to_be_visible(timeout=10000)
        assert zero(runtime)
        quiet()
        record("settings_pause",neutral=True,auto_resume=False,live_preview_restarted=True,camera_latch_rearmed=camera_rearmed)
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
        wait_for_fresh_frame(seq)
        assert ai.status()["camera_frame_fault_latched"]
        expect(arm).to_be_hidden()
        expect(arm).not_to_be_checked()
        assert zero(runtime)
        expect(page.locator("#aiSafetyRearm")).to_be_visible()
        page.once("dialog",lambda dialog:dialog.accept())
        page.locator("#aiSafetyRearm").click()
        wait(lambda: not ai.status()["camera_frame_fault_latched"])
        expect(arm).to_be_visible(timeout=10000)
        expect(arm).to_be_enabled(timeout=10000)
        expect(arm).not_to_be_checked()
        assert zero(runtime)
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
