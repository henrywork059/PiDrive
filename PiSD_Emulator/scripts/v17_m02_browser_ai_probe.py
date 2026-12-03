"""Real V17 browser authority scenarios on the existing Keras fixture.

All movement is virtual. Never save authority credentials in reports.
"""
import hashlib
import io
import zipfile
from PIL import Image
import json
import re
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
    manual_sid=None
    assert motor.hardware_enabled is False
    arm=page.locator("#aiEnableMotor")
    pad=page.locator("#aiManualDrivePad")
    primary=page.locator('[data-drive-mode="steering_and_throttle"]')
    mode_buttons=page.locator("#v17DrivingModeDock [data-drive-mode]")
    prediction=page.get_by_role("button",name="AI prediction only — no motor control")
    def idle():
        assert zero(runtime) and not ai.status()["running"] and not ai.status()["drive_output_enabled"]
    def no_pressed_modes():
        expect(page.locator("#v17DrivingModeDock [aria-pressed='true']")).to_have_count(0)
    def neutral_ack(response):
        payload=response.json()
        assert response.status==200 and payload.get("ok") is True,payload
        assert payload["ai"]["running"] is False and payload["ai"]["drive_output_enabled"] is False,payload
        assert payload["motor"]["manual_lease_active"] is False,payload
        assert all(abs(float(payload["motor"].get(k,1)))<=1e-6 for k in ("last_intended_left","last_intended_right","last_left","last_right")),payload
        return payload
    def record(name, **fields):
        report["cases"].append({"case":name,**fields})
        target.write_text(json.dumps(report,indent=2),encoding="utf-8")
    def shot(name):
        file=Path(evidence)/("v17-m02-"+name+".png")
        page.screenshot(path=str(file),full_page=True)
        report["screenshots"][file.name]=hashlib.sha256(file.read_bytes()).hexdigest()
    def arm_fresh():
        # Internal checkbox is only the readback of a real claim. The first
        # deliberate manual input requests authority but is not replayed.
        expect(pad).to_be_visible(timeout=15000)
        expect(arm).not_to_be_checked()
        motion=[]
        def collect(request):
            if request.method=="POST" and request.url.endswith("/api/control/manual"):
                motion.append(request.url)
        page.on("request",collect)
        try:
            pad.focus()
            page.keyboard.down("ArrowUp")
            expect(arm).to_be_checked(timeout=10000)
            page.keyboard.up("ArrowUp")
            assert motion==[],motion
            idle()
        finally:
            page.keyboard.up("ArrowUp")
            page.remove_listener("request",collect)
    def drive():
        expect(primary).to_be_enabled(timeout=15000)
        expect(primary).to_have_attribute("aria-pressed","false")
        primary.click()
        wait(lambda: ai.status()["drive_output_enabled"] and not zero(runtime))
        expect(primary).to_have_attribute("aria-pressed","true",timeout=15000)
        expect(page.locator("#aiReadyReason")).to_have_attribute("data-v17-header-warning","false")
        expect(page.locator(".v17-readiness .pisd-readiness-reason")).to_have_css("clip-path","inset(50%)")
        return ai.status()["last_raw_prediction"]
    def stop_all():
        page.locator("#aiStopAll").click()
        wait(lambda: not ai.status()["running"] and zero(runtime))
        expect(page.locator("body")).to_have_attribute("data-pisd-v17-transition","confirmed",timeout=15000)
        expect(arm).not_to_be_checked()
        no_pressed_modes()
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
        expect(page.locator("body")).to_have_attribute("data-v17-unified","true")
        expect(arm).to_be_hidden()
        idle(); no_pressed_modes()
        expect(page.locator("#aiLive")).to_have_count(0)
        expect(page.locator("#aiPreviewFrame")).to_have_attribute("data-preview-mode","live",timeout=15000)
        expect(pad).to_be_visible()
        expect(mode_buttons).to_have_count(3)
        expect(page.locator("#v17DrivingModeDock #v17DrivingModeStatus")).to_have_count(0)
        expect(page.locator(".v17-ready-slot #v17DrivingModeStatus")).to_have_class(re.compile(r"\bv17-visually-hidden\b"))
        expect(page.locator("#aiReadyReason")).to_have_attribute("data-v17-header-warning","false")
        expect(page.locator(".v17-readiness .pisd-readiness-reason")).to_have_css("clip-path","inset(50%)")
        # A pending visual-only prediction has no actuator authority. Hold
        # its real server response, issue emergency STOP, then release it.
        # The old preview/config button has been intentionally retired.
        visual_held=[]
        def hold_visual(route):
            visual_held.append((route,route.fetch()))
        page.route("**/api/ai/predict-once",hold_visual)
        try:
            prediction.click()
            wait_for_route_callbacks(page,visual_held,timeout_s=10)
            route,visual_response=visual_held.pop()
            assert visual_response.ok and visual_response.json().get("visual_only") is True
            page.evaluate("document.activeElement?.blur()")
            with page.expect_response(lambda r:r.request.method=="POST" and r.url.endswith("/api/ai/stop"),timeout=10000) as ai_stop:
                with page.expect_response(lambda r:r.request.method=="POST" and r.url.endswith("/api/control/stop"),timeout=10000) as control_stop:
                    page.keyboard.press("Space")
            assert ai_stop.value.ok and ai_stop.value.json()["ai"]["running"] is False
            neutral_ack(control_stop.value)
            route.fulfill(response=visual_response)
            expect(prediction).to_have_attribute("aria-pressed","false")
            guide=page.locator(".v17-manual-prediction-guide")
            expect(guide).to_be_hidden()
            expect(guide).to_have_css("display","none")
            assert guide.locator("path").evaluate_all("els=>els.every(e=>!e.getAttribute('d'))")
            expect(page.locator("body")).to_have_attribute("data-pisd-v17-transition","confirmed")
            idle();no_pressed_modes()
            record("space_stop_during_visual_prediction",late_response_discarded=True,backend_idle=True,neutral=True)
        finally:
            page.unroute("**/api/ai/predict-once",hold_visual)
        # Hold the *actual* V17 scoped mode CAS after the initial neutral
        # pause. Do not intercept the retired Classic config endpoint.
        # Exercise both independent STOP acknowledgements, each endpoint
        # refusing/losing feedback, explicit recovery and no queued start.
        scenarios=(
            ("space_stop_during_drive_config_save",None,None),
            ("space_stop_refused","/api/control/stop","refuse"),
            ("space_stop_feedback_lost","/api/control/stop","lost"),
            ("space_ai_stop_refused","/api/ai/stop","refuse"),
            ("space_ai_stop_feedback_lost","/api/ai/stop","lost"),
        )
        for name,failed_endpoint,failure in scenarios:
            page.wait_for_timeout(350)
            before=page.request.get(origin+"/api/settings?layout=v17").json()["settings"]["ai_mode"]["output_mode"]
            requested="steering_only" if before!="steering_only" else "steering_and_throttle"
            selected=page.locator('[data-drive-mode="'+requested+'"]')
            expect(selected).to_be_enabled(timeout=15000)
            held=[]; held_ai=[]; paths=[]; acknowledgements=[]; refused=[]; forbidden=[]
            def hold_cas(route):
                held.append(route)
            def observe(request):
                if request.method!="POST":return
                if request.url.endswith(("/api/ai/start","/api/v17/authority/claim","/api/control/manual")):
                    forbidden.append(request.url)
                if request.url.endswith("/api/ai/stop"):paths.append("/api/ai/stop")
                elif request.url.endswith("/api/control/stop"):paths.append("/api/control/stop")
            def stop_handler(endpoint):
                def handle(route):
                    if endpoint==failed_endpoint:
                        refused.append(endpoint)
                        if failure=="lost":route.abort("failed")
                        else:route.fulfill(status=503,content_type="application/json",body='{"ok":false,"message":"injected STOP refusal"}')
                        return
                    response=route.fetch()
                    if endpoint=="/api/control/stop":
                        neutral_ack(response)
                    else:
                        payload=response.json()
                        assert response.ok and payload["ai"]["running"] is False and payload["ai"]["drive_output_enabled"] is False
                    acknowledgements.append(endpoint)
                    if failure is None and endpoint=="/api/ai/stop":
                        held_ai.append((route,response))
                    else:route.fulfill(response=response)
                return handle
            page.route("**/api/settings/apply",hold_cas)
            try:
                # Capture transient presentation mutations throughout the
                # genuine mode transaction, not just its final state.
                page.evaluate("""()=>{
                    const status=document.querySelector('#v17DrivingModeStatus');
                    const header=document.querySelector('.v17-authority-warning');
                    window.__v17RoutineTextLeaks=[];
                    const check=()=>{
                        if(!status.classList.contains('v17-visually-hidden')&&status.dataset.tone==='neutral')
                            window.__v17RoutineTextLeaks.push(status.textContent);
                        if(!header.hidden&&!header.classList.contains('v17-visually-hidden')&&
                            ['Pausing driving — awaiting STOP.','STOP requested; confirm backend status.',
                             'Space STOP sent — waiting for neutral confirmation.'].includes(header.textContent))
                            window.__v17RoutineTextLeaks.push(header.textContent);
                    };
                    window.__v17RoutineTextObserver=new MutationObserver(check);
                    for(const el of [status,header])window.__v17RoutineTextObserver.observe(el,{attributes:true,childList:true,characterData:true,subtree:true});
                    check();
                }""")
                selected.click()
                wait_for_route_callbacks(page,held,timeout_s=10)
                idle()
                expect(page.locator("#v17DrivingModeDock #v17DrivingModeStatus")).to_have_count(0)
                expect(page.locator("#v17DrivingModeStatus")).to_have_class(re.compile(r"\bv17-visually-hidden\b"))
                assert page.evaluate("()=>window.__v17RoutineTextLeaks")==[]
                page.on("request",observe)
                control_handler=stop_handler("/api/control/stop")
                ai_handler=stop_handler("/api/ai/stop")
                page.route("**/api/control/stop",control_handler)
                page.route("**/api/ai/stop",ai_handler)
                try:
                    page.evaluate("document.activeElement?.blur()")
                    page.keyboard.press("Space")
                    if failure is None:
                        wait_for_route_callbacks(page,held_ai,timeout_s=10)
                        deadline=time.monotonic()+5
                        while "/api/control/stop" not in acknowledgements and time.monotonic()<deadline:
                            page.wait_for_timeout(10)
                        assert "/api/control/stop" in acknowledgements
                        expect(page.locator("body")).to_have_attribute("data-pisd-v17-transition","pending")
                        expect(page.locator(".v17-authority-warning")).to_contain_text("waiting for neutral confirmation")
                        expect(page.locator(".v17-authority-warning")).to_have_class(re.compile(r"\bv17-visually-hidden\b"))
                        expect(page.locator("#aiStopAll")).to_have_attribute("aria-busy","true")
                        expect(page.locator("#aiStopAll")).to_have_css("outline-style","dashed")
                        expect(page.locator("#aiStopAll")).to_be_enabled()
                        idle()
                        pending_route,pending_response=held_ai.pop()
                        pending_route.fulfill(response=pending_response)
                    expected="confirmed" if failure is None else "failed"
                    expect(page.locator("body")).to_have_attribute("data-pisd-v17-transition",expected,timeout=10000)
                    expect(page.locator("#aiStopAll")).to_have_attribute("aria-busy","false")
                    if failure:
                        warning=page.locator(".v17-authority-warning")
                        expect(warning).to_contain_text("Space STOP unconfirmed:")
                        expect(warning).not_to_have_class(re.compile(r"\bv17-visually-hidden\b"))
                        expect(warning).to_be_visible()
                    assert page.evaluate("()=>{window.__v17RoutineTextObserver.disconnect();return window.__v17RoutineTextLeaks}")==[]
                    assert sorted(paths)==["/api/ai/stop","/api/control/stop"],paths
                    assert sorted(acknowledgements)==sorted(set(("/api/ai/stop","/api/control/stop"))-({failed_endpoint} if failed_endpoint else set()))
                    assert refused==([failed_endpoint] if failed_endpoint else []),refused
                    idle()
                    cas=held.pop()
                    response=cas.fetch()
                    assert response.ok,response.status
                    cas.fulfill(response=response)
                    expect(page.locator("body")).not_to_have_attribute("data-v17-ai-activation-pending","true",timeout=15000)
                    # A late CAS is allowed to persist a neutral preference;
                    # neither that preference nor a stale request can activate.
                    assert forbidden==[],forbidden
                    assert sorted(paths)==["/api/ai/stop","/api/control/stop"],paths
                    expect(page.locator("body")).to_have_attribute("data-pisd-v17-transition",expected)
                    idle();no_pressed_modes()
                    if failure:
                        for button in mode_buttons.all():expect(button).to_be_disabled()
                    record(name,config_status=response.status,start_requests=0,transition=expected,backend_idle=True,neutral=True,auto_start_cancelled=True)
                finally:
                    page.unroute("**/api/control/stop",control_handler)
                    page.unroute("**/api/ai/stop",ai_handler)
                    page.remove_listener("request",observe)
            finally:
                page.unroute("**/api/settings/apply",hold_cas)
            if failure:
                page.wait_for_timeout(350)
                page.evaluate("document.activeElement?.blur()")
                with page.expect_response(lambda r:r.request.method=="POST" and r.url.endswith("/api/ai/stop"),timeout=10000) as recovered_ai:
                    with page.expect_response(lambda r:r.request.method=="POST" and r.url.endswith("/api/control/stop"),timeout=10000) as recovered_control:
                        page.keyboard.press("Space")
                assert recovered_ai.value.ok and recovered_ai.value.json()["ai"]["running"] is False
                neutral_ack(recovered_control.value)
                expect(page.locator("body")).to_have_attribute("data-pisd-v17-transition","confirmed")
                expect(primary).to_be_enabled(timeout=15000)
                expect(arm).not_to_be_checked()
                idle();no_pressed_modes()
                record(name+"_explicit_recovery",stop_status=200,ai_stop_status=200,neutral=True,action_enabled_after_ack=True,consent_unchecked=True)
        # Await actual post-STOP observation, not an arbitrary sleep or a
        # synthetic epoch. A successful STOP changes the server visual epoch.
        # Record the preflight and actual response for subsequent diagnosis.
        observed_epoch=ai.status()["manual_visual_epoch"]
        expect(prediction).to_have_attribute("data-v17-visual-epoch",str(observed_epoch),timeout=10000)
        # New visual-only equivalent of the retired contextual preview.
        with page.expect_response(lambda r:r.request.method=="POST" and r.url.endswith("/api/ai/predict-once"),timeout=15000) as visual:
            prediction.click()
        sample=visual.value.json()
        assert sample.get("visual_only") is True
        assert sample.get("manual_visual_epoch")==observed_epoch,{"observed_epoch":observed_epoch,"response_epoch":sample.get("manual_visual_epoch")}
        expect(prediction).to_have_attribute("aria-pressed","true")
        idle()
        shot("ai-preview-manual-consent")
        prediction.click()
        expect(prediction).to_have_attribute("aria-pressed","false")
        expect(page.locator(".v17-manual-prediction-guide")).to_be_hidden()
        record("contextual_preview_start_stop",preview_only=True,neutral=True,worker_started=False)
        # Begin capture before explicit AI authority. AIM-D08 requires
        # finalisation on AI deactivation; Manual recording starts explicitly later.
        expect(page.locator("#aiRecordingState")).to_have_attribute("data-v17-capture-state","off")
        page.locator("#aiRecordToggle").click()
        expect(page.locator("#aiRecordingState")).to_have_attribute("data-v17-capture-state","active",timeout=15000)
        m03_sid=recording_status()["active_session"]["session_id"]
        raw=drive()
        expect(arm).to_be_hidden()
        assert abs(raw["throttle"]-.8)<1e-4,raw
        wait(lambda: recording_status()["last_saved_record"].get("motor_state",{}).get("last_command",{}).get("control_source")=="ai")
        shot("ai-drive")
        # The confirmed-command corridor and worker raw prediction are
        # independent display choices. No separate visual inference is
        # permitted while the driving worker owns inference.
        actual_guide=page.locator(".v17-live-physical-guide")
        actual_toggle=page.locator("#aiOverlayToggle")
        expect(actual_toggle).to_have_attribute("aria-pressed","true")
        expect(page.locator("#aiOverlayPathSvg")).to_have_attribute("visibility","hidden")
        assert ai.status()["last_raw_prediction"]!=ai.status()["last_safe_command"]
        actual_toggle.click()
        expect(actual_toggle).to_have_attribute("aria-pressed","false")
        expect(actual_guide).to_be_hidden()
        actual_toggle.click()
        expect(actual_toggle).to_have_attribute("aria-pressed","true")
        # A short actual path may legitimately be outside the frame. Require
        # real projected pixels or an explicit unavailable-trajectory reason.
        page.wait_for_function("""()=>{const g=document.querySelector('.v17-live-physical-guide'),n=document.querySelector('.v17-live-physical-note');return g&&(!g.hasAttribute('hidden')&&!!g.querySelector('[data-physical=surface]').getAttribute('d')||!!n&&!n.hidden&&n.dataset.tone==='warning'&&n.textContent.includes('Trajectory outside camera view'));}""",timeout=10000)
        observed=[]
        def track_motion(request):
            if request.method=="POST" and request.url.endswith(("/api/ai/predict-once","/api/control/manual")):
                observed.append(request.url)
        page.on("request",track_motion)
        try:
            prediction.click()
            expect(prediction).to_have_attribute("aria-pressed","true")
            expect(prediction).to_have_attribute("data-v17-manual-prediction","shown",timeout=10000)
            assert ai.status()["visual_prediction_active"] is False
            expect(pad).to_be_hidden()
            page.keyboard.press("ArrowUp")
            page.wait_for_timeout(350)
            assert observed==[],observed
            assert ai.status()["drive_output_enabled"] is True
            assert not zero(runtime)
        finally:page.remove_listener("request",track_motion)
        shot("m07-dual-guide")
        record("m07_independent_guides",actual_toggle=True,raw_and_safe_distinct=True,worker_raw_display=True,visual_sampler_refused_during_drive=True,manual_input_blocked_during_drive=True)
        # Re-click the active mode to obtain confirmed neutral output before
        # the joystick is restored; no hidden takeover or automatic resume.
        with page.expect_response(lambda r:r.request.method=="POST" and r.url.endswith("/api/control/stop"),timeout=10000) as contextual_stop:
            primary.click()
        neutral_ack(contextual_stop.value)
        expect(primary).to_have_attribute("aria-pressed","false",timeout=15000)
        idle()
        stopped_readback=page.request.get(origin+"/api/ai/status")
        assert stopped_readback.ok
        neutral_ack(stopped_readback)
        expect(page.locator("#aiRecordingState")).to_have_attribute("data-v17-capture-state","off",timeout=15000)
        assert not recording_status()["active_session"]
        assert any(item["id"].endswith(m03_sid) for item in page.request.get(origin+"/api/recording/items").json()["collections"]["recordings"])
        record("contextual_drive_stop",backend_idle=True,drive_output_enabled=False,neutral=True,recording_finalized=True)
        expect(prediction).to_have_attribute("aria-pressed","true",timeout=10000)
        expect(prediction).to_have_attribute("data-v17-manual-prediction","shown",timeout=10000)
        idle();no_pressed_modes()
        prediction.click()
        expect(prediction).to_have_attribute("aria-pressed","false")
        wait(lambda:ai.status()["visual_prediction_active"] is False)
        raw=drive()
        assert abs(raw["throttle"]-.8)<1e-4,raw
        expect(pad).to_be_hidden()
        primary.click()
        expect(primary).to_have_attribute("aria-pressed","false",timeout=15000)
        idle()
        record("real_model_takeover",raw_prediction=raw,explicit_mode_stop=True,neutral=True,ai_mode=ai.status()["mode"])
        expect(pad).to_be_visible(timeout=15000)
        expect(arm).not_to_be_checked()
        page.locator("#aiRecordToggle").click()
        expect(page.locator("#aiRecordingState")).to_have_attribute("data-v17-capture-state","active",timeout=15000)
        manual_sid=recording_status()["active_session"]["session_id"]
        assert manual_sid!=m03_sid
        manual_requests=[]
        def watch_manual(request):
            if request.method=="POST" and request.url.endswith("/api/control/manual"):manual_requests.append(request.url)
        page.on("request",watch_manual)
        try:
            pad.focus()
            page.keyboard.down("ArrowUp")
            expect(arm).to_be_checked(timeout=10000)
            page.keyboard.down("ArrowUp")
            page.wait_for_timeout(350)
            assert manual_requests==[],manual_requests
            idle()
            page.keyboard.up("ArrowUp")
            with page.expect_response(lambda r:r.request.method=="POST" and r.url.endswith("/api/control/manual"),timeout=10000) as accepted:
                page.keyboard.press("ArrowUp")
            assert accepted.value.ok
            wait(lambda:not zero(runtime))
        finally:
            page.keyboard.up("ArrowUp")
            page.remove_listener("request",watch_manual)
        manual_status=ai.status()
        assert manual_status["running"] is False and manual_status["drive_output_enabled"] is False
        snapshot=runtime.status()["engine"]["motor"]
        record("held_input_rejected_fresh_accepted",manual_status=accepted.value.status,virtual_output=[snapshot["left_intended"],snapshot["right_intended"]],ai_idle=True,ai_drive_output_enabled=False)
        wait(lambda: recording_status()["last_saved_record"].get("motor_state",{}).get("last_command",{}).get("control_source")=="manual")
        assert recording_status()["active_session"]["session_id"]==manual_sid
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
        assert recording_status()["active_session"]["session_id"]==manual_sid
        shot("settings-neutral")
        page.locator("#v17SettingsBack").click()
        page.wait_for_url("**/drive?mode=ai")
        expect(page.locator("body")).to_have_attribute("data-pisd-v17","ai")
        expect(arm).to_be_hidden()
        no_pressed_modes()
        returned_ai=page.request.get(origin+"/api/ai/status")
        assert returned_ai.ok,returned_ai.status
        returned_state=returned_ai.json()["ai"]
        assert returned_state["running"] is False and returned_state["drive_output_enabled"] is False,returned_state
        assert zero(runtime)
        # Leaving the AI page for Settings interrupts its camera stream.
        # Automatic live preview reconnects; verify advancing frames before
        # any later fresh drive consent; clear a latched camera fault only
        # after neutral output and a newly observed frame.
        frame_before=camera.get_jpeg_frame_info()[1]
        expect(page.locator("#aiPreviewFrame")).to_have_attribute("data-preview-mode","live",timeout=15000)
        wait_for_fresh_frame(frame_before)
        camera_rearmed=False
        if ai.status()["camera_frame_fault_latched"]:
            expect(page.locator("#aiSafetyRearm")).to_be_visible()
            assert zero(runtime)
            page.once("dialog",lambda dialog:dialog.accept())
            page.locator("#aiSafetyRearm").click()
            wait(lambda: not ai.status()["camera_frame_fault_latched"])
            camera_rearmed=True
        expect(pad).to_be_visible(timeout=10000)
        expect(arm).to_be_hidden()
        assert zero(runtime)
        quiet()
        record("settings_pause",neutral=True,auto_resume=False,live_preview_restarted=True,camera_latch_rearmed=camera_rearmed)
        wait(lambda: recording_status()["last_saved_record"].get("motor_state",{}).get("last_command",{}).get("control_source")=="stopped")
        assert recording_status()["active_session"]["session_id"]==manual_sid
        page.locator("#aiRecordToggle").click()
        expect(page.locator("#aiRecordingState")).to_have_attribute("data-v17-capture-state","off",timeout=15000)
        assert not recording_status()["active_session"]
        items=page.request.get(origin+"/api/recording/items").json()["collections"]["recordings"]
        all_sources=set()
        sessions=[]
        for sid,kind in ((m03_sid,"ai"),(manual_sid,"manual")):
            item=next(x for x in items if x["id"].endswith(sid))
            download=page.request.get(origin+"/api/recording/download.zip",params={"kind":"recording","id":item["id"]})
            assert download.ok
            data=download.body()
            dest=Path(evidence)/("v17-m03-active-ai-recording.zip" if kind=="ai" else "v17-m03-manual-recording.zip")
            dest.write_bytes(data)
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
                    assert row["session_id"]==sid and label["session_id"]==sid
                    with Image.open(io.BytesIO(z.read(prefix+"/"+label["frame"]))) as im: im.verify()
                if kind=="ai":
                    assert "ai" in sources,sources
                    assert any(r["ai_output"].get("raw",{}).get("throttle",0)>.7 for r in records)
                else:
                    assert {"manual","stopped"}<=sources,sources
            all_sources.update(sources)
            sessions.append({"session_id":sid,"frames":len(labels),"sources":sorted(str(x) for x in sources),
                             "zip_sha256":hashlib.sha256(data).hexdigest(),"zip_file":dest.name})
        assert {"ai","manual","stopped"}<=all_sources,all_sources
        (Path(evidence)/"v17-m03-active-ai.json").write_text(json.dumps({"revision":revision,"hardware_enabled":False,**sessions[0],"sessions":sessions,"combined_sources":sorted(str(x) for x in all_sources)},indent=2),encoding="utf-8")
        m03_sid=manual_sid=None
        # Hold a real browser motion HTTP request until STOP revokes its token.
        if not arm.is_checked():arm_fresh()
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
        with page.expect_response(lambda r:r.request.method=="POST" and r.url.endswith("/api/control/stop"),timeout=10000) as stop:
            page.locator("#aiStopAll").click()
        neutral_ack(stop.value)
        result=delayed[0].fetch()
        assert result.status==409,result.status
        delayed[0].fulfill(response=result)
        page.unroute("**/api/control/manual",hold)
        expect(page.locator("body")).to_have_attribute("data-pisd-v17-transition","confirmed",timeout=10000)
        expect(arm).not_to_be_checked()
        quiet()
        record("delayed_real_request",status=result.status,neutral=True)
        # Real worker camera stall and explicit rearm; no auto restart.
        drive()
        prediction.click()
        expect(prediction).to_have_attribute("data-v17-manual-prediction","shown",timeout=10000)
        assert controller.post("/api/scenarios/camera-fault",base_url=control_origin,json={"active":True}).status_code==200
        wait(lambda: ai.status()["camera_frame_fault_latched"] and zero(runtime) and not ai.status()["running"])
        expect(arm).not_to_be_checked(timeout=10000)
        expect(page.locator("#aiReadyReason")).to_have_attribute("data-tone","danger")
        expect(page.locator("#aiReadyReason")).to_have_attribute("data-v17-header-warning","true")
        expect(page.locator(".v17-readiness .pisd-readiness-reason")).to_have_css("clip-path","none")
        expect(page.locator("#aiReadyReason")).to_be_visible()
        expect(prediction).to_have_attribute("aria-pressed","false",timeout=10000)
        shot("camera-fault")
        assert controller.post("/api/scenarios/camera-fault",base_url=control_origin,json={"active":False}).status_code==200
        seq=camera.get_jpeg_frame_info()[1]
        wait_for_fresh_frame(seq)
        assert ai.status()["camera_frame_fault_latched"]
        expect(arm).to_be_hidden()
        expect(arm).not_to_be_checked()
        no_pressed_modes()
        assert zero(runtime)
        expect(page.locator("#aiSafetyRearm")).to_be_visible()
        page.once("dialog",lambda dialog:dialog.accept())
        page.locator("#aiSafetyRearm").click()
        wait(lambda: not ai.status()["camera_frame_fault_latched"])
        expect(pad).to_be_visible(timeout=10000)
        expect(primary).to_be_enabled(timeout=10000)
        expect(arm).not_to_be_checked()
        assert zero(runtime)
        quiet()
        expect(prediction).to_have_attribute("aria-pressed","false")
        record("camera_fault_explicit_recovery",latched_before_rearm=True,neutral=True,auto_resume=False)
        # Inject actual model inference exception into running real worker.
        drive()
        prediction.click()
        expect(prediction).to_have_attribute("data-v17-manual-prediction","shown",timeout=10000)
        with patch.object(ai,"_predict_from_jpeg",side_effect=RuntimeError("V17 test inference fault")):
            wait(lambda: not ai.status()["running"] and zero(runtime))
            expect(arm).not_to_be_checked(timeout=10000)
        quiet()
        expect(prediction).to_have_attribute("aria-pressed","false",timeout=10000)
        record("model_worker_fault",neutral=True,authority_revoked=True,visual_intent_cleared=True)
        drive()
        stop_all()
        quiet()
        expect(prediction).to_have_attribute("aria-pressed","false")
        # An explicit new selection after fault recovery may survive confirmed
        # red STOP; no automatic sampling or drive restart from old intent.
        drive()
        prediction.click()
        expect(prediction).to_have_attribute("data-v17-manual-prediction","shown",timeout=10000)
        stop_all()
        quiet()
        expect(prediction).to_have_attribute("aria-pressed","true",timeout=10000)
        expect(prediction).to_have_attribute("data-v17-manual-prediction","shown",timeout=10000)
        idle()
        shot("explicit-restart-stop")
        record("fresh_restart",neutral_after_stop=True,visual_only_retained=True)
        # Space STOP must retain the same explicitly selected display while
        # confirming both independent STOP responses and zero motor output.
        drive()
        page.evaluate("document.activeElement?.blur()")
        with page.expect_response(lambda r:r.request.method=="POST" and r.url.endswith("/api/ai/stop"),timeout=10000) as ai_stop:
            with page.expect_response(lambda r:r.request.method=="POST" and r.url.endswith("/api/control/stop"),timeout=10000) as control_stop:
                page.keyboard.press("Space")
        assert ai_stop.value.ok and ai_stop.value.json()["ai"]["running"] is False
        neutral_ack(control_stop.value)
        expect(page.locator("body")).to_have_attribute("data-pisd-v17-transition","confirmed",timeout=15000)
        expect(prediction).to_have_attribute("aria-pressed","true",timeout=10000)
        expect(prediction).to_have_attribute("data-v17-manual-prediction","shown",timeout=10000)
        idle();no_pressed_modes();quiet()
        record("space_stop_retained_visual",neutral=True,worker_idle=True,visual_only_retained=True)
        # All six directed switches through the real browser and fence.
        full="steering_and_throttle"
        fixed="steering_only"
        manual="steering_manual_throttle"
        itinerary=[full,fixed,manual,full,manual,fixed,full]
        prior=None
        for requested in itinerary:
            selected=page.locator('[data-drive-mode="'+requested+'"]')
            expect(selected).to_be_enabled(timeout=15000)
            selected.click()
            expect(selected).to_have_attribute("aria-pressed","true",timeout=15000)
            expect(page.locator("#v17DrivingModeDock [aria-pressed='true']")).to_have_count(1)
            wait(lambda: ai.status()["drive_output_enabled"] and ai.status()["settings"]["output_mode"]==requested)
            if requested==manual:
                assert zero(runtime)
                throttle=page.locator("#v17ManualThrottlePad")
                expect(throttle).to_be_visible()
                expect(throttle).to_have_attribute("aria-disabled","false")
                throttle.focus()
                page.keyboard.down("ArrowUp")
                try: wait(lambda:not zero(runtime))
                finally: page.keyboard.up("ArrowUp")
                wait(lambda:zero(runtime))
                assert ai.status()["drive_output_enabled"] is True
                expect(selected).to_have_attribute("aria-pressed","true")
            else:
                wait(lambda:not zero(runtime))
            if prior is not None:
                record("aim_mode_switch",previous=prior,selected=requested,confirmed=True)
            prior=requested
        stop_all()
        idle()
        # AIM-D04 already verified retained visual-only prediction. Stop
        # that independent sampler explicitly before RS07 takes manual input.
        if prediction.get_attribute("aria-pressed")=="true":
            prediction.click()
            expect(prediction).to_have_attribute("aria-pressed","false")
        wait(lambda:ai.status().get("visual_prediction_active") is False)
        idle()
        # RS07: use real trusted browser input and an actual virtual output,
        # not just a synthetic pointer event or a neutral pre-resize check.
        original_viewport=page.viewport_size
        arm_fresh()
        expect(pad).to_be_visible(timeout=10000)
        box=pad.bounding_box()
        assert box and box["width"]>=88 and box["height"]>=88,box
        page.mouse.move(box["x"]+box["width"]*.5,box["y"]+box["height"]*.22)
        motion_after=[]
        def watch_after_resize(request):
            if request.method=="POST" and request.url.endswith("/api/control/manual"):
                motion_after.append(request.post_data_json)
        try:
            with page.expect_response(lambda r:r.request.method=="POST" and r.url.endswith("/api/control/manual"),timeout=10000) as initial_motion:
                page.mouse.down()
            assert initial_motion.value.ok,initial_motion.value.status
            wait(lambda:not zero(runtime))
            # Require the actual cancellation STOP, not merely waiting for
            # the independent manual watchdog to expire.
            with page.expect_response(lambda r:r.request.method=="POST" and r.url.endswith("/api/control/stop"),timeout=10000) as resize_stop:
                page.set_viewport_size({"width":1024,"height":768})
            neutral_ack(resize_stop.value)
            wait(lambda:zero(runtime))
            resized=pad.bounding_box()
            assert resized and any(abs(box[k]-resized[k])>1 for k in ("x","y","width","height")),(box,resized)
            page.on("request",watch_after_resize)
            try:
                page.mouse.move(resized["x"]+resized["width"]*.5,resized["y"]+resized["height"]*.22,steps=5)
                page.mouse.up()
                quiet()
                assert not any(abs(float(x.get("steering",0)))>1e-6 or abs(float(x.get("throttle",0)))>1e-6 for x in motion_after),motion_after
                idle()
                shot("rs07-manual-gesture-resized-neutral")
                record("rs07_manual_gesture_resize",before=box,after=resized,stop_status=resize_stop.value.status,neutral=True,nonzero_replay=False)
            finally:
                page.remove_listener("request",watch_after_resize)
        finally:
            page.mouse.up()
            page.request.post(origin+"/api/control/stop",data={})
            page.set_viewport_size(original_viewport)
        # RS07: qualify the existing emulator-only throttle path, not the
        # unrelated forward-throttle/model changes in PR #148.
        stop_all()
        throttle_mode=page.locator('[data-drive-mode="steering_manual_throttle"]')
        throttle_pad=page.locator("#v17ManualThrottlePad")
        for input_kind in ("mouse","touch"):
            expect(throttle_mode).to_be_enabled(timeout=15000)
            throttle_mode.click()
            wait(lambda:ai.status()["running"] and ai.status()["drive_output_enabled"])
            expect(throttle_mode).to_have_attribute("aria-pressed","true",timeout=15000)
            expect(throttle_pad).to_have_attribute("aria-disabled","false",timeout=15000)
            assert zero(runtime)
            box=throttle_pad.bounding_box()
            assert box and min(box["width"],box["height"])>=44,box
            page.evaluate("""()=>{
                window.__rs09ThrottlePointer=null;
                document.querySelector('#v17ManualThrottlePad').addEventListener('pointerdown',e=>{
                    window.__rs09ThrottlePointer={type:e.pointerType,trusted:e.isTrusted,id:e.pointerId};
                },{once:true});
            }""")
            x=box["x"]+box["width"]*.5
            y=box["y"]+box["height"]*.22
            cdp=None
            touch_active=False
            replay=[]
            def throttle_request(request):
                if request.method=="POST" and request.url.endswith("/api/ai/manual-throttle"):
                    replay.append(request.post_data_json["throttle"])
            def response_value(response,nonzero):
                return (response.request.method=="POST" and response.url.endswith("/api/ai/manual-throttle")
                        and (abs(response.request.post_data_json["throttle"])>1e-6)==nonzero)
            try:
                if input_kind=="touch":
                    cdp=page.context.new_cdp_session(page)
                    cdp.send("Emulation.setTouchEmulationEnabled",{"enabled":True,"maxTouchPoints":1})
                else:
                    page.mouse.move(x,y)
                with page.expect_response(lambda r:response_value(r,True),timeout=10000) as held:
                    if cdp:
                        cdp.send("Input.dispatchTouchEvent",{"type":"touchStart","touchPoints":[{"x":x,"y":y,"id":1}]})
                        touch_active=True
                    else:
                        page.mouse.down()
                assert held.value.ok and held.value.json()["ok"],held.value.status
                event=page.evaluate("window.__rs09ThrottlePointer")
                assert event and event["trusted"] and event["type"]==input_kind,event
                wait(lambda:not zero(runtime))
                with page.expect_response(lambda r:response_value(r,False),timeout=10000) as release:
                    page.set_viewport_size({"width":1024,"height":768})
                data=release.value.json()
                assert release.value.ok and data["ok"] and abs(data["manual_throttle"])<=1e-6,data
                wait(lambda:zero(runtime))
                after=throttle_pad.bounding_box()
                assert after and any(abs(box[k]-after[k])>1 for k in ("x","y","width","height")),(box,after)
                page.on("request",throttle_request)
                try:
                    x2=after["x"]+after["width"]*.5
                    y2=after["y"]+after["height"]*.22
                    if cdp:
                        cdp.send("Input.dispatchTouchEvent",{"type":"touchMove","touchPoints":[{"x":x2,"y":y2,"id":1}]})
                        cdp.send("Input.dispatchTouchEvent",{"type":"touchEnd","touchPoints":[]})
                        touch_active=False
                    else:
                        page.mouse.move(x2,y2,steps=5)
                        page.mouse.up()
                    page.wait_for_timeout(int((motor.manual_command_timeout_s+.35)*1000))
                    assert zero(runtime) and all(abs(v)<=1e-6 for v in replay),replay
                    assert abs(ai.status()["manual_throttle"]["value"])<=1e-6
                    shot("rs07-throttle-"+input_kind+"-resize-neutral")
                    record("rs07_throttle_"+input_kind+"_resize",trusted=True,before=box,after=after,
                           neutral_status=release.value.status,neutral=True,nonzero_replay=False)
                finally:
                    page.remove_listener("request",throttle_request)
            finally:
                # Only cancel a still-open Chromium touch sequence. An
                # acknowledged touchEnd already closed it. Cleanup failures
                # must never bypass the explicit virtual STOP or restoration.
                try:
                    if cdp:
                        try:
                            if touch_active:
                                cdp.send("Input.dispatchTouchEvent",{"type":"touchCancel","touchPoints":[]})
                        finally:
                            try:
                                cdp.send("Emulation.setTouchEmulationEnabled",{"enabled":False})
                            finally:
                                cdp.detach()
                    else:
                        page.mouse.up()
                finally:
                    try:
                        stop_all()
                    finally:
                        page.set_viewport_size(original_viewport)
        # Restore the prior mode used by the existing downstream scenarios.
        drive()
        stop_all()
        idle()
    except Exception as exc:
        report["errors"].append(str(exc))
        raise
    finally:
        # Existing server STOP and restoration, including exceptional exit.
        controller.post("/api/scenarios/camera-fault",base_url=control_origin,json={"active":False})
        page.request.post(origin+"/api/control/stop",data={})
        if m03_sid is not None or manual_sid is not None: page.request.post(origin+"/api/recording/stop",data={})
        target.write_text(json.dumps(report,indent=2),encoding="utf-8")
