"""V17 M01: real virtual-runtime/browser shell regression, no motor enable."""
import hashlib
import json
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import expect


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
                classic_ids[mode] = page.locator("[id]").evaluate_all("(els)=>els.map(e=>e.id)")
                assert page.locator("body").get_attribute("data-pisd-v17") is None
            for mode, frame, arm, live, stop in (
                ("manual","#mdrvPreviewFrame","#mdrvArm","#mdrvLiveCamera","#mdrvStopTop"),
                ("ai","#aiPreviewFrame","#aiEnableMotor","#aiLive","#aiStopAll"),
            ):
                case = {"mode":mode,"viewport":[width,height]}
                report["cases"].append(case)
                try:
                    if mode == "manual":
                        page.goto(origin+"/drive?mode=manual",wait_until="domcontentloaded")
                    else:
                        page.get_by_role("navigation",name="Driving cockpit mode").get_by_role("link",name="AI",exact=True).click()
                    expect(page.locator("body")).to_have_attribute("data-pisd-v17-ready","true")
                    expect(page.locator("body")).to_have_attribute("data-pisd-v17",mode)
                    expect(page.locator("#v17ModeNav [aria-current=page]")).to_have_text("Manual" if mode=="manual" else "AI")
                    expect(page.locator(arm)).not_to_be_checked()
                    ids = page.locator("[id]").evaluate_all("(els)=>els.map(e=>e.id)")
                    assert sorted(i for i in ids if i!="v17ModeNav")==sorted(classic_ids[mode]), "legacy DOM IDs changed"
                    assert page.locator("#mdrvPreviewFrame,#aiPreviewFrame").count()==1
                    scripts=page.locator("script[src]").evaluate_all("(els)=>els.map(e=>new URL(e.src).pathname)")
                    assert sum(s.endswith("/manual_drive.js") or s.endswith("/ai_mode.js") for s in scripts)==1, scripts
                    assert sum(s.endswith("/global_space_stop.js") for s in scripts)==1, scripts
                    if mode=="manual":
                        prediction=page.get_by_role("button",name="Toggle AI prediction")
                        expect(prediction).to_have_count(1)
                        expect(prediction).to_have_attribute("aria-pressed","false")
                        assert page.locator(".v17-manual-prediction-guide").count()==1
                    neutral()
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
                    offset=len(requests)
                    page.locator(live).click()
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
                    targets=[page.locator(stop)]
                    if mode=="manual":
                        targets.append(prediction)
                    else:
                        targets.extend([page.locator("#aiOverlayToggle"),page.get_by_role("button",name="AI guide: On")])
                    accessibility=[]
                    for control in targets:
                        control.scroll_into_view_if_needed()
                        control.focus()
                        info=control.evaluate("""e=>{const r=e.getBoundingClientRect(),s=getComputedStyle(e),hit=document.elementFromPoint(r.x+r.width/2,r.y+r.height/2);return {label:e.getAttribute('aria-label')||e.textContent.trim(),width:r.width,height:r.height,focused:document.activeElement===e,hit:hit===e||e.contains(hit),outline:s.outlineStyle,visible:r.top>=0&&r.bottom<=innerHeight+1}}""")
                        assert info["label"] and info["width"]>=44 and info["height"]>=44 and info["focused"] and info["hit"] and info["visible"],info
                        accessibility.append(info)
                    if mode=="ai":
                        for button in targets[1:]:
                            button.focus()
                            prior=button.get_attribute("aria-pressed")
                            button.press("Enter")
                            expect(button).to_have_attribute("aria-pressed","false" if prior=="true" else "true")
                            button.press("Space")
                            expect(button).to_have_attribute("aria-pressed",prior)
                    neutral()
                    case["m07_accessibility"]=accessibility
                    page.evaluate("document.activeElement?.blur();window.scrollTo(0,0)")
                    page.wait_for_timeout(2000)
                    quiet=len(requests)
                    page.wait_for_timeout(6000)
                    quiet_events=requests[quiet:]
                    allowed={"/api/status","/api/camera/fps-stats"} if mode=="manual" else {"/api/ai/status"}
                    assert all(method=="GET" and path in allowed for method,path,_ in quiet_events),quiet_events
                    case["quiet_requests"]=[path for _,path,_ in quiet_events]
                    case["stream_requests"]=sum(method=="GET" and path=="/video_feed" for method,path,_ in requests[offset:])
                    assert case["stream_requests"]==1,case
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
                    assert stop_paths==(["/api/ai/stop","/api/control/stop"] if mode=="ai" else ["/api/control/stop"]),stop_paths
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
            link=page.get_by_role("navigation",name="Driving cockpit mode").get_by_role("link",name="Manual",exact=True)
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
            expect(page.locator("body")).to_have_attribute("data-pisd-v17","manual")
            page.unroute("**/api/control/stop",capture_ack)
            assert acknowledgements, "No backend STOP acknowledgement captured"
            acknowledgement=acknowledgements[0]
            assert acknowledgement["ok"] and acknowledgement["motor"]["manual_lease_active"] is False
            assert not acknowledgement["ai"]["running"] and not acknowledgement["ai"]["drive_output_enabled"]
            assert all(abs(acknowledgement["motor"][k])<=1e-6 for k in ("last_left","last_right","last_intended_left","last_intended_right"))
            expect(page.locator("body")).to_have_attribute("data-pisd-v17","manual")
            report["cases"][-1]["m02_transition"]={"failed_ack_blocked":True,"confirmed_neutral_retry":True}
            page.wait_for_timeout(1500)
            for method,path,body in requests[offset:]:
                if method=="POST":
                    assert path in ("/api/control/stop","/api/ai/stop","/api/ai/manual-correction"),(path,body)
                    if path=="/api/ai/manual-correction":
                        payload=json.loads(body or "{}")
                        assert payload.get("steering")==0 and payload.get("throttle")==0,payload
            neutral()
            page.get_by_role("link",name="Classic layout").click()
            page.wait_for_url(origin+"/manual-drive",timeout=20000)
            expect(page.locator("#manualDriveShell")).to_be_visible()
            assert page.locator("body").get_attribute("data-pisd-v17") is None
            assert page.locator("#drivingCockpitToggle").is_visible()
            report["cases"][-1]["return_and_classic_verified"]=True
        finally:
            context.close()
            (output/"v17-m01-shell.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
        neutral()
    # Use the real running emulator iframe, not a different simulated origin.
    generation=runtime.status()["generation"]
    outer_page.bring_to_front()
    outer_page.locator("#pisdFrame").evaluate("(el,url)=>{el.src=url;}",origin+"/drive?mode=manual")
    frame=outer_page.frame_locator("#pisdFrame")
    expect(frame.locator("body")).to_have_attribute("data-pisd-v17-ready","true",timeout=20000)
    expect(frame.locator("#mdrvStopTop")).to_be_visible()
    frame.get_by_role("navigation",name="Driving cockpit mode").get_by_role("link",name="AI",exact=True).click()
    expect(frame.locator("body")).to_have_attribute("data-pisd-v17","ai",timeout=20000)
    expect(frame.locator("#aiStopAll")).to_be_visible()
    expect(frame.locator("#aiEnableMotor")).not_to_be_checked()
    assert runtime.status()["generation"]==generation
    neutral()
    path=output/"v17-m01-iframe-ai.png"
    outer_page.screenshot(path=str(path))
    report["iframe"]={"file":path.name,"sha256":hashlib.sha256(path.read_bytes()).hexdigest(),"generation":generation,"authorization":False}
    frame.get_by_role("link",name="Classic layout").click()
    expect(frame.locator("body:not([data-pisd-v17]) #aiModeShell")).to_be_visible(timeout=20000)
    expect(frame.locator("#aiModeShell")).to_be_visible()
    assert frame.locator("body").get_attribute("data-pisd-v17") is None
    neutral()
    (output/"v17-m01-shell.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
    return report
