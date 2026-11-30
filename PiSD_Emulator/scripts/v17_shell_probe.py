"""V17 M01 browser regression; active movement cases use virtual motors only."""
import hashlib
import json
import time
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import expect


def capture_v17_settings_classic_guard(browser, runtime, origin, output, revision):
    """Verify Settings Classic exits wait for a real neutral STOP acknowledgement."""
    output = Path(output)
    report = {"revision":revision,"hardware_enabled":False,"cases":[]}
    assert runtime.status()["hardware_enabled"] is False

    def motor():
        return runtime.status()["engine"]["motor"]

    def moving():
        state=motor()
        return max(abs(state.get("left_intended",0)),abs(state.get("right_intended",0)))>.001

    def confirmed_neutral(payload):
        state=payload.get("motor",{})
        ai=payload.get("ai",{})
        return payload.get("ok") is True and state.get("manual_lease_active") is False and \
            ai.get("running") is False and ai.get("drive_output_enabled") is False and \
            all(isinstance(state.get(key),(int,float)) and abs(state[key])<=1e-6 for key in
                ("last_intended_left","last_intended_right","last_left","last_right"))

    context=browser.new_context(viewport={"width":1024,"height":768})
    active=context.new_page()
    settings=None
    try:
        active.goto(origin+"/drive?mode=manual",wait_until="domcontentloaded")
        expect(active.locator("body")).to_have_attribute("data-pisd-v17-ready","true")
        expect(active.locator("#aiEnableMotor")).to_be_checked(timeout=10000)
        active.locator("#aiManualDrivePad").focus()
        active.keyboard.down("ArrowUp")
        deadline=time.monotonic()+8
        while time.monotonic()<deadline and not moving():
            active.wait_for_timeout(50)
        assert moving(),"V17 manual keyboard input did not produce virtual output"
        settings_link=active.locator("a.v17-settings-link")
        transition_status=active.locator(".v17-authority-warning")
        active_url=active.url
        pages_before=len(context.pages)
        settings_link.click(button="middle")
        expect(transition_status).to_contain_text("Use a normal click",timeout=5000)
        active.wait_for_timeout(150)
        assert active.url==active_url and len(context.pages)==pages_before
        assert moving(),"Middle-click on Settings must not stop or abandon the active virtual command"
        # A normal modified click is also an alternate-tab gesture. It must be
        # blocked while keyboard activation and an unmodified click stay valid.
        settings_link.click(modifiers=["Control"])
        expect(transition_status).to_contain_text("Use a normal click",timeout=5000)
        active.wait_for_timeout(150)
        assert active.url==active_url and len(context.pages)==pages_before and moving()
        report["cases"].append({"case":"settings_alternate_tab_gestures_blocked","command_still_active":True,"navigation_blocked":True})

        # Load Settings directly only as a fixture to exercise outbound Classic
        # link gestures while the first page keeps virtual output active. This
        # does not cover direct URL entry or cross-tab transition coordination.
        report["scope_limits"]=["Separate Settings fixture is direct-loaded only to test outbound link gestures; typed/direct URL entry and global cross-tab coordination are not covered."]
        settings=context.new_page()
        settings.goto(origin+"/settings?layout=v17&return=manual",wait_until="domcontentloaded")
        expect(settings.locator("body.v17-settings-page")).to_be_visible()
        settings.locator('[data-category="Diagnostics"]').click()
        classic=settings.get_by_role("link",name="Classic Manual Drive")
        status=settings.locator("#v17SettingsStatus")

        def blocked_middle_click(link,label):
            before_url=settings.url
            before_pages=len(context.pages)
            link.click(button="middle")
            expect(status).to_contain_text("Use a normal click",timeout=5000)
            settings.wait_for_timeout(150)
            assert settings.url==before_url and len(context.pages)==before_pages,label
            assert moving(),label+" must not stop the active virtual command"
            report["cases"].append({"case":label,"navigation_blocked":True,"command_still_active":True})

        classic_links=[
            (classic,"classic_manual_middle_click_blocked"),
            (settings.get_by_role("link",name="Classic AI Mode"),"classic_ai_middle_click_blocked"),
            (settings.get_by_role("link",name="All Classic settings / import / export"),"classic_settings_middle_click_blocked"),
        ]
        assert {urlsplit(link.get_attribute("href")).path for link,_ in classic_links}=={"/manual-drive","/ai-mode","/settings"}
        for link,label in classic_links:blocked_middle_click(link,label)

        # Right-click and drag-to-open alternatives must not expose the native
        # link menu/drag behavior; the status remains available to assistive tech.
        classic.evaluate("""a=>a.addEventListener('contextmenu',e=>{
            a.dataset.probeContextmenuPrevented=String(e.defaultPrevented);
        },{once:true})""")
        classic.click(button="right")
        expect(status).to_contain_text("Use a normal click",timeout=5000)
        assert classic.get_attribute("data-probe-contextmenu-prevented")=="true"
        before_url=settings.url;before_pages=len(context.pages)
        drag_prevented=classic.evaluate("""a=>{const event=new Event('dragstart',{bubbles:true,cancelable:true});
            a.dispatchEvent(event);return event.defaultPrevented;}""")
        assert drag_prevented
        assert settings.url==before_url and len(context.pages)==before_pages and moving()
        report["cases"].append({"case":"classic_contextmenu_and_drag_blocked","navigation_blocked":True,"command_still_active":True})

        settings.locator('[data-category="Driving"]').click()
        blocked_middle_click(settings.get_by_role("link",name="Motor tuning (separate safety workflow)"),"classic_motor_tuning_middle_click_blocked")
        settings.locator('[data-category="Diagnostics"]').click()

        def fail_stop(route):
            route.fulfill(status=503,content_type="application/json",
                          body='{"ok":false,"message":"injected settings STOP acknowledgement failure"}')
        settings.route("**/api/control/stop",fail_stop)
        original_url=settings.url
        classic.click()
        expect(status).to_contain_text("Classic transition blocked",timeout=10000)
        expect(settings.locator("body.v17-settings-page")).to_be_visible()
        assert settings.url==original_url
        assert moving(),"Failed STOP acknowledgement must not allow the active command to remain unobserved during navigation"
        report["cases"].append({"case":"manual_fallback_failed_ack","navigation_blocked":True,"command_still_active":True})
        settings.unroute("**/api/control/stop",fail_stop)

        manual_acks=[]
        def capture_manual_stop(route):
            response=route.fetch();manual_acks.append(response.json());route.fulfill(response=response)
        settings.route("**/api/control/stop",capture_manual_stop)
        with settings.expect_response(lambda response:response.request.method=="POST" and
                urlsplit(response.url).path=="/api/control/stop",timeout=10000):
            classic.click()
        settings.unroute("**/api/control/stop",capture_manual_stop)
        assert manual_acks,"Classic Manual did not issue STOP"
        payload=manual_acks[0]
        assert confirmed_neutral(payload),payload
        expect(settings).to_have_url(origin+"/manual-drive",timeout=10000)
        assert not moving(),motor()
        report["cases"].append({"case":"manual_fallback_confirmed_ack","navigation_completed":True,"neutral_ack":True})
        active.keyboard.up("ArrowUp")

        settings.goto(origin+"/settings?layout=v17&return=manual",wait_until="domcontentloaded")
        expect(status).to_contain_text("Saved settings loaded.",timeout=15000)
        settings.locator('[data-category="Diagnostics"]').click()
        classic_settings=settings.get_by_role("link",name="All Classic settings / import / export")
        settings_acks=[]
        def capture_settings_stop(route):
            response=route.fetch();settings_acks.append(response.json());route.fulfill(response=response)
        settings.route("**/api/control/stop",capture_settings_stop)
        with settings.expect_response(lambda response:response.request.method=="POST" and
                urlsplit(response.url).path=="/api/control/stop",timeout=10000):
            classic_settings.click()
        settings.unroute("**/api/control/stop",capture_settings_stop)
        assert settings_acks and confirmed_neutral(settings_acks[0]),settings_acks
        expect(settings).to_have_url(origin+"/settings",timeout=10000)
        expect(settings.locator("body.settings-page")).to_be_visible()
        expect(settings.locator("body.v17-settings-page")).to_have_count(0)
        report["cases"].append({"case":"classic_settings_primary_click_confirmed_ack","navigation_completed":True,"neutral_ack":True})

        settings.goto(origin+"/settings?layout=v17&return=manual",wait_until="domcontentloaded")
        expect(status).to_contain_text("Saved settings loaded.",timeout=15000)
        settings.locator('[data-category="Driving"]').click()
        motor_tuning=settings.get_by_role("link",name="Motor tuning (separate safety workflow)")
        tuning_acks=[]
        def capture_tuning_stop(route):
            response=route.fetch();tuning_acks.append(response.json());route.fulfill(response=response)
        settings.route("**/api/control/stop",capture_tuning_stop)
        with settings.expect_response(lambda response:response.request.method=="POST" and
                urlsplit(response.url).path=="/api/control/stop",timeout=10000):
            motor_tuning.click()
        settings.unroute("**/api/control/stop",capture_tuning_stop)
        assert tuning_acks and confirmed_neutral(tuning_acks[0]),tuning_acks
        expect(settings).to_have_url(origin+"/motor-tuning",timeout=10000)
        expect(settings.locator("body.v17-settings-page")).to_have_count(0)
        report["cases"].append({"case":"motor_tuning_primary_click_confirmed_ack","navigation_completed":True,"neutral_ack":True})

        ai_settings=context.new_page()
        try:
            ai_settings.goto(origin+"/settings?layout=v17&return=ai",wait_until="domcontentloaded")
            ai_settings.locator('[data-category="Diagnostics"]').click()
            ai_acks=[]
            def capture_ai_stop(route):
                response=route.fetch();ai_acks.append(response.json());route.fulfill(response=response)
            ai_settings.route("**/api/control/stop",capture_ai_stop)
            with ai_settings.expect_response(lambda response:response.request.method=="POST" and
                    urlsplit(response.url).path=="/api/control/stop",timeout=10000):
                ai_settings.get_by_role("link",name="Classic AI Mode").click()
            ai_settings.unroute("**/api/control/stop",capture_ai_stop)
            assert ai_acks,"Classic AI did not issue STOP"
            ai_payload=ai_acks[0]
            assert confirmed_neutral(ai_payload),ai_payload
            expect(ai_settings.locator("#aiModeShell")).to_be_visible(timeout=10000)
            assert not moving(),motor()
            report["cases"].append({"case":"ai_fallback_confirmed_ack","navigation_completed":True,"neutral_ack":True})
        finally:
            ai_settings.close()

        # Re-enter Manual V17 and prove the ordinary Settings link holds its
        # navigation until the real STOP response confirms neutral/idle state.
        active.goto(origin+"/drive?mode=manual",wait_until="domcontentloaded")
        expect(active.locator("body")).to_have_attribute("data-pisd-v17-ready","true")
        expect(active.locator("#aiEnableMotor")).to_be_checked(timeout=10000)
        active.locator("#aiManualDrivePad").focus()
        active.keyboard.down("ArrowUp")
        deadline=time.monotonic()+8
        while time.monotonic()<deadline and not moving():
            active.wait_for_timeout(50)
        assert moving(),"Re-entered Manual V17 did not produce virtual output"
        settings_acks=[]
        settings_capture={}
        def capture_primary_settings_stop(route):
            response=route.fetch()
            try:
                payload=response.json()
            except Exception as exc:
                payload=None
                settings_capture["json_error"]=str(exc)
            # Record the HTTP status and document location while the neutral
            # response is still held, then always release it before asserting.
            # Raising inside this callback would strand the browser request.
            settings_capture.update({"http_ok":response.ok,"status":response.status,
                                     "url_before_fulfill":active.url})
            settings_acks.append(payload)
            route.fulfill(response=response)
        active.route("**/api/control/stop",capture_primary_settings_stop)
        with active.expect_response(lambda response:response.request.method=="POST" and
                urlsplit(response.url).path=="/api/control/stop",timeout=10000):
            active.locator("a.v17-settings-link").click()
        active.unroute("**/api/control/stop",capture_primary_settings_stop)
        assert settings_capture.get("http_ok") is True,settings_capture
        assert settings_capture.get("status")==200,settings_capture
        assert settings_capture.get("url_before_fulfill")==origin+"/drive?mode=manual",settings_capture
        assert settings_acks and settings_acks[0] is not None and confirmed_neutral(settings_acks[0]),(settings_capture,settings_acks)
        expect(active).to_have_url(origin+"/settings?layout=v17&return=ai",timeout=10000)
        expect(active.locator("body.v17-settings-page")).to_be_visible()
        assert not moving(),motor()
        active.keyboard.up("ArrowUp")
        report["cases"].append({"case":"manual_active_primary_settings_confirmed_ack","navigation_completed":True,"neutral_ack":True})
    except Exception as exc:
        report["failure"]=str(exc)
        raise
    finally:
        try:
            active.keyboard.up("ArrowUp")
            active.request.post(origin+"/api/control/stop",data={})
        except Exception:
            pass
        context.close()
        (output/"v17-m01-settings-classic-transition.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
    return report


def capture_v17_shell(browser, runtime, origin, output, revision, outer_page):
    output = Path(output)
    report = {"revision": revision, "hardware_enabled": False, "cases": []}
    assert runtime.status()["hardware_enabled"] is False

    def neutral():
        motor = runtime.status()["engine"]["motor"]
        assert abs(motor["left_intended"]) < .001 and abs(motor["right_intended"]) < .001, motor

    def alignment(page, selector):
        return page.locator(selector).evaluate("""f => {
          const i=f.querySelector('img'),o=f.querySelector('.mdrv-drive-overlay');
          const r=e=>{const b=e.getBoundingClientRect();return [b.x,b.y,b.width,b.height]};
          return {image:r(i),overlay:r(o),natural:[i.naturalWidth,i.naturalHeight],
                  fit:getComputedStyle(i).objectFit,viewport:[innerWidth,innerHeight]};
        }""")

    # Isolated cold entry, refusal and recovery: no user camera button,
    # no repeated start request, and no automatic motor/AI authorization.
    cold=browser.new_context(viewport={"width":1024,"height":768})
    try:
        page=cold.new_page()
        page.bring_to_front()
        neutral()
        stopped=page.request.post(origin+"/api/camera/stop",data={})
        assert stopped.ok and stopped.json().get("ok") is True,stopped.status
        starts=[]
        def refuse_start(route):
            starts.append(route.request.url)
            route.fulfill(status=503,content_type="application/json",body=json.dumps({"ok":False,"message":"Injected camera startup refusal"}))
        page.route("**/api/camera/start",refuse_start)
        page.goto(origin+"/drive?mode=manual",wait_until="domcontentloaded")
        expect(page.locator("#v17CameraActions")).to_have_attribute("data-state","error",timeout=15000)
        expect(page.locator("#v17CameraActions")).to_be_visible()
        expect(page.locator("#mdrvLiveCamera")).to_have_count(0)
        expect(page.locator("#aiPreviewFrame")).not_to_have_attribute("data-preview-mode","live")
        expect(page.locator("body")).to_have_attribute("data-v17-unified","true")
        expect(page.locator("#v17DrivingModeDock [aria-pressed='true']")).to_have_count(0)
        page.wait_for_timeout(3000)
        assert len(starts)==1,starts
        expect(page.locator("#aiEnableMotor")).not_to_be_checked()
        neutral()
        page.unroute("**/api/camera/start")
        with page.expect_response(lambda res:res.url.endswith("/api/camera/start") and res.request.method=="POST",timeout=15000) as started:
            page.reload(wait_until="domcontentloaded")
        assert started.value.ok and started.value.json().get("ok") is True
        expect(page.locator("#aiPreviewFrame")).to_have_attribute("data-preview-mode","live",timeout=15000)
        page.wait_for_function("""()=>{const i=document.querySelector('#aiPreviewFrame img');return i.naturalWidth>0&&new URL(i.currentSrc||i.src,location.href).pathname==='/video_feed';}""",timeout=15000)
        expect(page.locator("#aiEnableMotor")).to_be_hidden()
        expect(page.locator("#v17DrivingModeDock [aria-pressed='true']")).to_have_count(0)
        ai=runtime._app.config["pisd_services"]["ai_drive"].status()
        assert ai["running"] is False and ai["drive_output_enabled"] is False
        neutral()
        report["camera_autostart"]={"cold_failure_visible":True,"single_attempt":True,"reload_recovery":True,"automatic_motion":False,"neutral_emulator_claim_permitted":True}
    finally:
        cold.close()

    for width, height in ((1440,900),(390,844)):
        context = browser.new_context(viewport={"width":width,"height":height})
        try:
            page = context.new_page()
            page.bring_to_front()
            errors = []
            requests = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            def observe(request):
                parsed = urlsplit(request.url)
                if parsed.path.startswith("/api/") or parsed.path == "/video_feed":
                    requests.append((request.method, parsed.path, request.post_data))
            page.on("request", observe)
            classic_ids = {}
            for mode, route in (("manual","/manual-drive"),("ai","/ai-mode")):
                page.goto(origin+route,wait_until="domcontentloaded")
                # Only the retired overlay meter IDs may differ from Classic.
                removed_overlay_ids = {
                    "manual": ["mdrvOverlayThrottleFill","mdrvOverlayThrottleValue","mdrvOverlaySteeringFill","mdrvOverlaySteeringValue","mdrvOverlayLeftValue","mdrvOverlayRightValue"],
                    "ai": ["aiOverlayThrottleFill","aiOverlayThrottleValue","aiOverlaySteeringFill","aiOverlaySteeringValue","aiOverlayRawSteering","aiOverlayRawThrottle","aiOverlayLeftValue","aiOverlayRightValue"],
                }
                for meter_id in removed_overlay_ids[mode]:
                    expect(page.locator("#"+meter_id)).to_have_count(1)
                expect(page.locator(".mdrv-overlay-meter")).to_have_count(2)
                expect(page.locator(".mdrv-overlay-wheel-row")).to_have_count(1)
                classic_ids[mode] = [element_id for element_id in page.locator("[id]").evaluate_all("(els)=>els.map(e=>e.id)")
                                     if element_id not in removed_overlay_ids[mode]]
                assert page.locator("body").get_attribute("data-pisd-v17") is None
            for mode, frame, arm, live, stop in (
                ("manual","#aiPreviewFrame","#aiEnableMotor","#aiLive","#aiStopAll"),
                ("ai","#aiPreviewFrame","#aiEnableMotor","#aiLive","#aiStopAll"),
            ):
                case = {"mode":mode,"viewport":[width,height]}
                report["cases"].append(case)
                try:
                    page.goto(origin+"/drive?mode="+mode,wait_until="domcontentloaded")
                    expect(page.locator("body")).to_have_attribute("data-pisd-v17-ready","true")
                    expect(page.locator("body")).to_have_attribute("data-pisd-v17","ai")
                    expect(page.locator("body")).to_have_attribute("data-v17-unified","true")
                    expect(page.locator("#v17ModeNav")).to_be_hidden()
                    expect(page.locator("#v17ModeNav a")).to_have_count(0)
                    expect(page.locator("header .v17-settings-link")).to_have_count(1)
                    expect(page.locator("#v17JoystickDock .mdrv-drag-pad")).to_be_visible()
                    expect(page.locator(arm)).to_be_hidden()
                    expect(page.locator("#v17DrivingModeDock button")).to_have_count(3)
                    expect(page.locator("#v17DrivingModeDock [aria-pressed='true']")).to_have_count(0)
                    ids=page.locator("[id]").evaluate_all("(els)=>els.map(e=>e.id)")
                    from collections import Counter
                    assert all(count==1 for count in Counter(ids).values()),Counter(ids)
                    # The unified view intentionally retires the old manual
                    # controller. Verify actual shared controls and the
                    # Classic inventory separately instead of comparing
                    # unlike documents ID-for-ID.
                    required={"aiPreviewFrame","aiEnableMotor","aiStopAll","aiManualDrivePad","aiRecordToggle","aiSaveSnapshot","aiOverlayToggle","v17AIOutputOpen","v17DrivingModeDock","v17CameraStage","v17JoystickDock"}
                    assert required<=set(ids),required-set(ids)
                    assert page.locator("#mdrvPreviewFrame,#aiPreviewFrame").count()==1
                    for meter_id in removed_overlay_ids["ai"]:
                        expect(page.locator("#"+meter_id)).to_have_count(0)
                    expect(page.locator(".mdrv-overlay-meter,.mdrv-overlay-wheel-row")).to_have_count(0)
                    expect(page.locator(".v17-capture-readout")).to_have_count(1)
                    expect(page.locator(".v17-capture-readout strong")).to_have_count(2)
                    scripts=page.locator("script[src]").evaluate_all("(els)=>els.map(e=>new URL(e.src).pathname)")
                    assert sum(s.endswith("/manual_drive.js") or s.endswith("/ai_mode.js") for s in scripts)==1,scripts
                    assert sum(s.endswith("/ai_mode.js") for s in scripts)==1,scripts
                    assert sum(s.endswith("/global_space_stop.js") for s in scripts)==1,scripts
                    prediction=page.get_by_role("button",name="AI prediction only — no motor control")
                    expect(prediction).to_have_count(1)
                    expect(prediction).to_have_attribute("aria-pressed","false")
                    expect(page.locator(".v17-manual-prediction-guide")).to_have_count(1)
                    expect(page.locator("#v17AIPrimaryAction")).to_be_hidden()
                    ai=runtime._app.config["pisd_services"]["ai_drive"]
                    assert not ai.status()["running"] and not ai.status()["drive_output_enabled"]
                    neutral()
                    expect(page.locator(live)).to_have_count(0)
                    expect(page.locator(frame)).to_have_attribute("data-preview-mode","live",timeout=15000)
                    page.wait_for_function("""s => { const i=document.querySelector(s+' img');return i&&new URL(i.currentSrc||i.src,location.href).pathname==='/video_feed'&&i.naturalWidth>0; }""",arg=frame,timeout=15000)
                    # Decoded synthetic frames exercise the real rendering
                    # geometry independently of the emulator camera's aspect.
                    case["aspect_cases"]=[]
                    for fw,fh in ((640,480),(1280,720),(480,480)):
                        page.locator(frame+" img").evaluate("""async (img, dims) => {
                          const [w,h]=dims;
                          img.src='data:image/svg+xml,'+encodeURIComponent('<svg xmlns="http://www.w3.org/2000/svg" width="'+w+'" height="'+h+'"><rect width="100%" height="100%" fill="#37556a"/></svg>');
                          await img.decode();
                        }""",[fw,fh])
                        page.wait_for_function("""([s,w,h])=>{const f=document.querySelector(s),i=f.querySelector('img'),o=f.querySelector('.mdrv-drive-overlay'),a=i.getBoundingClientRect(),b=o.getBoundingClientRect();return i.naturalWidth===w&&i.naturalHeight===h&&a.height>0&&Math.abs(a.width/a.height-w/h)<.03&&['x','y','width','height'].every(k=>Math.abs(a[k]-b[k])<=2)&&getComputedStyle(i).objectFit==='contain';}""",arg=[frame,fw,fh],timeout=10000)
                        case["aspect_cases"].append(alignment(page,frame))
                    # Reload after the synthetic geometry fixture; warm camera
                    # entry must reconnect exactly one stream without a start POST.
                    offset=len(requests)
                    page.reload(wait_until="domcontentloaded")
                    expect(page.locator(frame)).to_have_attribute("data-preview-mode","live",timeout=15000)
                    page.wait_for_function("""s => { const i=document.querySelector(s+' img');return i&&new URL(i.currentSrc||i.src,location.href).pathname==='/video_feed'&&i.naturalWidth>0; }""",arg=frame,timeout=15000)
                    for theme in ("dark","light","contrast"):
                        # Existing presentation application, no persisted setting change.
                        page.evaluate("""theme => { const p=window.PiSDPanelPresentation; p.apply({...p.read(),theme}); window.scrollTo(0,0); }""",theme)
                        page.wait_for_function("""s=>{const f=document.querySelector(s),i=f.querySelector('img'),o=f.querySelector('.mdrv-drive-overlay'),a=i.getBoundingClientRect(),b=o.getBoundingClientRect();return scrollY===0&&a.height>0&&['x','y','width','height'].every(k=>Math.abs(a[k]-b[k])<=2)&&getComputedStyle(i).objectFit==='contain';}""",arg=frame,timeout=10000)
                        geom=alignment(page,frame)
                        assert abs(geom["image"][2]/geom["image"][3]-geom["natural"][0]/geom["natural"][1])<.03,geom
                        assert geom["image"][1]<height and geom["image"][1]+geom["image"][3]<=height+2,geom
                        stop_box=page.locator(stop).bounding_box()
                        assert stop_box and stop_box["height"]>=44 and stop_box["y"]>=0 and stop_box["y"]+stop_box["height"]<=height,stop_box
                        case.setdefault("themes",{})[theme]={"geometry":geom,"stop":stop_box}
                        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth+1")
                        path=output/f"v17-m01-{mode}-{width}-{theme}.png"
                        page.screenshot(path=str(path))
                        case["themes"][theme]["file"]=path.name
                        case["themes"][theme]["sha256"]=hashlib.sha256(path.read_bytes()).hexdigest()
                    # M07: keyboard and pointer accessibility of independent
                    # guide toggles in every tested layout. No motor enable.
                    targets=[page.locator(stop),page.locator("#aiOverlayToggle"),prediction,*page.locator("#v17DrivingModeDock button").all()]
                    accessibility=[]
                    for control in targets:
                        control.scroll_into_view_if_needed()
                        control.focus()
                        info=control.evaluate("""e=>{const r=e.getBoundingClientRect(),s=getComputedStyle(e),hit=document.elementFromPoint(r.x+r.width/2,r.y+r.height/2);return {label:e.getAttribute('aria-label')||e.textContent.trim(),width:r.width,height:r.height,focused:document.activeElement===e,hit:hit===e||e.contains(hit),outline:s.outlineStyle,visible:r.top>=0&&r.bottom<=innerHeight+1}}""")
                        assert info["label"] and info["width"]>=44 and info["height"]>=44 and info["focused"] and info["hit"] and info["visible"],info
                        accessibility.append(info)
                    button=page.locator("#aiOverlayToggle")
                    button.focus()
                    prior=button.get_attribute("aria-pressed")
                    button.press("Enter")
                    expect(button).to_have_attribute("aria-pressed","false" if prior=="true" else "true")
                    button.press("Space")
                    expect(button).to_have_attribute("aria-pressed",prior)
                    # No model is deployed in the frame suite; exercise the
                    # refusal using keyboard activation, not fake success.
                    assert not ai.status()["model_ready"]
                    prediction.focus()
                    prediction.press("Enter")
                    expect(prediction).to_have_attribute("aria-pressed","false")
                    expect(prediction).to_have_attribute("title",__import__("re").compile("no AI model deployed"))
                    expect(page.locator(".v17-manual-prediction-guide")).to_be_hidden()
                    neutral()
                    # Release the permitted neutral startup claim before
                    # the original read-only request-count window.
                    page.locator(stop).click()
                    expect(page.locator("body")).to_have_attribute("data-pisd-v17-transition","confirmed")
                    expect(page.locator(arm)).not_to_be_checked()
                    case["m07_accessibility"]=accessibility
                    page.evaluate("document.activeElement?.blur();window.scrollTo(0,0)")
                    page.wait_for_timeout(2000)
                    quiet=len(requests)
                    page.wait_for_timeout(6000)
                    quiet_events=requests[quiet:]
                    allowed={"/api/ai/status"}
                    assert all(method=="GET" and path in allowed for method,path,_ in quiet_events),quiet_events
                    case["quiet_requests"]=[path for _,path,_ in quiet_events]
                    case["stream_requests"]=sum(method=="GET" and path=="/video_feed" for method,path,_ in requests[offset:])
                    assert case["stream_requests"]==1,case
                    assert not any(method=="POST" and path=="/api/camera/start" for method,path,_ in requests[offset:]),requests[offset:]
                    case["warm_camera_reused"]=True
                    neutral()
                    expect(page.locator(arm)).not_to_be_checked()
                    # The original STOP dispatcher must retain the AI-specific
                    # stop request on the new URL, not just the motor STOP.
                    page.evaluate("document.activeElement?.blur()")
                    stop_offset=len(requests)
                    with page.expect_request(lambda r:r.method=="POST" and urlsplit(r.url).path=="/api/control/stop",timeout=10000):
                        page.keyboard.press("Space")
                    page.wait_for_timeout(350)
                    stop_paths=[p for m,p,_ in requests[stop_offset:] if m=="POST"]
                    assert len(stop_paths)==2 and stop_paths.count("/api/ai/stop")==1 and stop_paths.count("/api/control/stop")==1,stop_paths
                    case["space_stop_paths"]=stop_paths
                    neutral()
                    assert not errors,errors
                except Exception as exc:
                    case["failure"]=str(exc)
                    raise
                finally:
                    (output/"v17-m01-shell.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
            # M02: failed neutral acknowledgement must keep the current
            # document locked. The retry must use the real backend STOP.
            link=page.locator("a.v17-settings-link")
            def fail_stop(route):
                route.fulfill(status=503,content_type="application/json",body='{"ok":false,"message":"injected acknowledgement failure"}')
            page.route("**/api/control/stop",fail_stop)
            link.click()
            expect(page.locator("body")).to_have_attribute("data-pisd-v17-transition","failed")
            expect(page.locator("body")).to_have_attribute("data-pisd-v17","ai")
            expect(page.locator("#aiEnableMotor")).to_be_disabled()
            neutral()
            page.unroute("**/api/control/stop",fail_stop)
            # No authority/config write, camera start or nonzero manual
            # request may be caused by mode selection.
            offset=len(requests)
            acknowledgements=[]
            def capture_ack(route):
                result=route.fetch()
                acknowledgements.append(result.json())
                route.fulfill(response=result)
            page.route("**/api/control/stop",capture_ack)
            link.click()
            expect(page).to_have_url(origin+"/settings?layout=v17&return=ai",timeout=20000)
            page.unroute("**/api/control/stop",capture_ack)
            assert acknowledgements, "No backend STOP acknowledgement captured"
            acknowledgement=acknowledgements[0]
            assert acknowledgement["ok"] and acknowledgement["motor"]["manual_lease_active"] is False
            assert not acknowledgement["ai"]["running"] and not acknowledgement["ai"]["drive_output_enabled"]
            assert all(abs(acknowledgement["motor"][k])<=1e-6 for k in ("last_left","last_right","last_intended_left","last_intended_right"))
            expect(page.locator("body.v17-settings-page")).to_be_visible()
            report["cases"][-1]["m02_transition"]={"failed_ack_blocked":True,"confirmed_neutral_retry":True}
            page.wait_for_timeout(1500)
            for method,path,body in requests[offset:]:
                if method=="POST":
                    assert path in ("/api/control/stop","/api/ai/stop","/api/ai/manual-correction"),(path,body)
                    if path=="/api/ai/manual-correction":
                        payload=json.loads(body or "{}")
                        assert payload.get("steering")==0 and payload.get("throttle")==0,payload
            neutral()
            expect(page.locator("#v17SettingsStatus")).to_have_text("Saved settings loaded.",timeout=15000)
            diagnostics=page.locator('[data-category="Diagnostics"]')
            diagnostics.click()
            expect(diagnostics).to_have_attribute("aria-pressed","true")
            expect(page.get_by_role("link",name="Classic Manual Drive")).to_be_visible()
            expect(page.get_by_role("link",name="Classic AI Mode")).to_be_visible()
            page.get_by_role("link",name="Classic Manual Drive").click()
            page.wait_for_url(origin+"/manual-drive",timeout=20000)
            expect(page.locator("#manualDriveShell")).to_be_visible()
            assert page.locator("body").get_attribute("data-pisd-v17") is None
            assert page.locator("#drivingCockpitToggle").is_visible()
            report["cases"][-1]["return_and_classic_verified"]=True
        finally:
            context.close()
            (output/"v17-m01-shell.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
        neutral()
    report["settings_classic_transition"]=capture_v17_settings_classic_guard(
        browser,runtime,origin,output,revision)
    # Use the real running emulator iframe, not a different simulated origin.
    generation=runtime.status()["generation"]
    outer_page.bring_to_front()
    outer_page.locator("#pisdFrame").evaluate("(el,url)=>{el.src=url;}",origin+"/drive?mode=manual")
    frame=outer_page.frame_locator("#pisdFrame")
    expect(frame.locator("body")).to_have_attribute("data-pisd-v17-ready","true",timeout=20000)
    expect(frame.locator("#aiStopAll")).to_be_visible()
    expect(frame.locator("body")).to_have_attribute("data-v17-unified","true")
    outer_page.locator("#pisdFrame").evaluate("(el,url)=>{el.src=url;}",origin+"/drive?mode=ai")
    expect(frame.locator("body")).to_have_attribute("data-pisd-v17","ai",timeout=20000)
    expect(frame.locator("#aiStopAll")).to_be_visible()
    expect(frame.locator("#aiEnableMotor")).to_be_hidden()
    expect(frame.locator("#v17DrivingModeDock [aria-pressed='true']")).to_have_count(0)
    assert not runtime._app.config["pisd_services"]["ai_drive"].status()["drive_output_enabled"]
    assert runtime.status()["generation"]==generation
    neutral()
    path=output/"v17-m01-iframe-ai.png"
    outer_page.screenshot(path=str(path))
    report["iframe"]={"file":path.name,"sha256":hashlib.sha256(path.read_bytes()).hexdigest(),"generation":generation,"authorization":False}
    frame.get_by_role("link",name="Settings").click()
    expect(frame.locator("body.v17-settings-page")).to_be_visible(timeout=20000)
    frame.locator('[data-category="Diagnostics"]').click()
    frame.get_by_role("link",name="Classic AI Mode").click()
    expect(frame.locator("body:not([data-pisd-v17]) #aiModeShell")).to_be_visible(timeout=20000)
    expect(frame.locator("#aiModeShell")).to_be_visible()
    assert frame.locator("body").get_attribute("data-pisd-v17") is None
    neutral()
    (output/"v17-m01-shell.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
    return report
