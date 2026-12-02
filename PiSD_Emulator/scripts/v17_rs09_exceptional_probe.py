"""RS09 real Chromium touch, browser-tab zoom and exceptional layout evidence.

Isolated virtual runtime only. The temporary unpacked extension changes only
its disposable Chromium tab's native zoom; no runtime or user-profile change.
"""
import base64
import hashlib
import io
import json
import tempfile
from pathlib import Path

from PIL import Image
from playwright.sync_api import expect


TARGETS = "#v17CorridorControls > button,#v17UnifiedCaptureDock .v17-capture-button,#v17DrivingModeDock > button,#aiManualDrivePad"


def capture_rs09_exceptional(chromium, browser, runtime, origin, repo_root, output, revision):
    output = Path(output)
    report = {"revision": revision, "hardware_enabled": False, "checks": [], "errors": []}
    target = output / "v17-rs09-exceptional.json"
    assert runtime.status()["hardware_enabled"] is False

    def save():
        target.write_text(json.dumps(report, indent=2), encoding="utf-8")

    def neutral():
        status = runtime.status()
        assert status["hardware_enabled"] is False and status["running"]
        assert all(abs(status["engine"]["motor"][k]) < .001
                   for k in ("left_intended", "right_intended"))
        ai = runtime._app.config["pisd_services"]["ai_drive"].status()
        assert not ai["running"] and not ai["drive_output_enabled"]

    def shot(page, name):
        file = output / ("rs09-exception-" + name + ".png")
        assert not file.exists(), file
        # Native tab zoom changes devicePixelRatio and CSS viewport width.
        # Playwright's default screenshot clip cropped the zoomed surface
        # on the previous candidate. Capture the Chromium viewport surface
        # without a CSS-coordinate clip, then require complete pixel bounds.
        metrics = page.evaluate("()=>({viewport:[innerWidth,innerHeight],dpr:devicePixelRatio})")
        cdp = page.context.new_cdp_session(page)
        try:
            result = cdp.send("Page.captureScreenshot", {
                "format":"png", "fromSurface":True, "captureBeyondViewport":False,
            })
        finally:
            cdp.detach()
        raw = base64.b64decode(result["data"], validate=True)
        file.write_bytes(raw)
        with Image.open(io.BytesIO(raw)) as image:
            image.load()
            assert image.format == "PNG", image.format
            pixels = list(image.size)
        expected = [round(d*metrics["dpr"]) for d in metrics["viewport"]]
        assert all(abs(actual-wanted)<=3 for actual,wanted in zip(pixels,expected)), {
            "file":file.name, "actual_pixels":pixels, "expected_pixels":expected, **metrics,
        }
        return {"file":file.name,"sha256":hashlib.sha256(raw).hexdigest(),
                "capture_pixels":pixels,"expected_pixels":expected,**metrics}

    def stop_geometry(page):
        data = page.locator("#aiStopAll").evaluate("""el=>{
            const r=el.getBoundingClientRect(),hit=document.elementFromPoint(r.x+r.width/2,r.y+r.height/2);
            return {rect:[r.x,r.y,r.width,r.height],hit:!!hit&&el.contains(hit),
                viewport:[innerWidth,innerHeight],scroll:[scrollY,document.body.scrollTop]};
        }""")
        x,y,w,h = data["rect"]
        vw,vh = data["viewport"]
        assert data["hit"] and w>=44 and h>=44 and x>=0 and y>=0 and x+w<=vw+1 and y+h<=vh+1,data
        return data

    def stop(page, touch=False):
        with page.expect_response(lambda r:r.request.method=="POST" and r.url.endswith("/api/control/stop"), timeout=15000) as response:
            if touch:
                page.locator("#aiStopAll").tap()
            else:
                page.locator("#aiStopAll").click()
        body=response.value.json()
        assert response.value.ok and body["ok"] and body["motor"]["manual_lease_active"] is False,body
        assert all(abs(float(body["motor"][k]))<=1e-6 for k in
                   ("last_left","last_right","last_intended_left","last_intended_right")),body
        expect(page.locator("body")).to_have_attribute("data-pisd-v17-transition","confirmed")
        neutral()

    def open_page(page):
        page.on("pageerror", lambda e:report["errors"].append(str(e)))
        page.goto(origin+"/drive?mode=ai",wait_until="domcontentloaded")
        expect(page.locator("body")).to_have_attribute("data-pisd-v17-ready","true")
        expect(page.locator("#aiPreviewFrame")).to_have_attribute("data-preview-mode","live",timeout=15000)
        page.wait_for_function("document.querySelector('#aiPreviewFrame img').naturalWidth>0")
        neutral()

    def layout(page, name, flow=False):
        page.evaluate("window.scrollTo(0,0);document.body.scrollTop=0")
        page.wait_for_function("""()=>{
            const s=document.querySelector('#v17CameraStage'),i=document.querySelector('#aiPreviewFrame img');
            const o=document.querySelector('#aiPreviewFrame .mdrv-drive-overlay');
            if(!s.dataset.v17SizingProfile||!i.naturalWidth)return false;
            const a=i.getBoundingClientRect(),b=o.getBoundingClientRect();
            return a.width>0&&a.height>0&&['x','y','width','height'].every(k=>Math.abs(a[k]-b[k])<=2);
        }""",timeout=15000)
        if flow:
            expect(page.locator("#v17CameraStage")).to_have_attribute("data-v17-control-layout","flow")
        data=page.evaluate("""selector=>{
            const s=document.querySelector('#v17CameraStage'),r=e=>{const b=e.getBoundingClientRect();return [b.x,b.y,b.width,b.height]};
            const all=[...document.querySelectorAll(selector)].filter(e=>e.getClientRects().length);
            const image=document.querySelector('#aiPreviewFrame img');
            return {viewport:[innerWidth,innerHeight],dpr:devicePixelRatio,layout:s.dataset.v17ControlLayout,
                profile:s.dataset.v17SizingProfile,scrollWidth:Math.max(document.documentElement.scrollWidth,document.body.scrollWidth),
                image:r(image),natural:[image.naturalWidth,image.naturalHeight],fit:getComputedStyle(image).objectFit,
                buttons:all.map(e=>({name:e.getAttribute('aria-label')||e.title||e.textContent.trim(),rect:r(e)}))};
        }""",TARGETS)
        assert data["scrollWidth"]<=data["viewport"][0]+1,data
        assert data["fit"]=="contain" and abs(data["image"][2]/data["image"][3]-data["natural"][0]/data["natural"][1])<.03,data
        assert len(data["buttons"])==8,data
        def overlap(a,b):
            return min(a[0]+a[2],b[0]+b[2])>max(a[0],b[0])+1 and min(a[1]+a[3],b[1]+b[3])>max(a[1],b[1])+1
        for idx,item in enumerate(data["buttons"]):
            assert item["name"] and min(item["rect"][2:])>=44,item
            assert not any(overlap(item["rect"],other["rect"]) for other in data["buttons"][idx+1:]),data
        data["stop_top"]=stop_geometry(page)
        data["screenshots"]=[shot(page,name+"-top")]
        data["scrolled_hits"]=[]
        # Persist the initial geometry and evidence even if a subsequent
        # individual hit assertion fails; the index still rejects errors.
        report["checks"].append({"case":name,**data})
        save()
        # Reach the real controls even when a short viewport scrolls. STOP
        # must remain hit-testable in the sticky header, not just in DOM.
        for target_index,element in enumerate(page.locator(TARGETS).all(),1):
            if not element.is_visible():
                continue
            element.evaluate("e=>e.scrollIntoView({block:'center',inline:'nearest'})")
            page.wait_for_function("""()=>{
                const e=document.querySelector('#aiStopAll'),r=e.getBoundingClientRect();
                return e.contains(document.elementFromPoint(r.x+r.width/2,r.y+r.height/2));
            }""")
            hit=element.evaluate("""e=>{
                const r=e.getBoundingClientRect(),t=document.elementFromPoint(r.x+r.width/2,r.y+r.height/2);
                const header=document.querySelector('.v17-topbar').getBoundingClientRect();
                return {name:e.getAttribute('aria-label')||e.title||e.textContent.trim(),
                    hit:!!t&&e.contains(t),rect:[r.x,r.y,r.width,r.height],
                    obstructing_element:t?.id||t?.className?.baseVal||String(t?.className||''),
                    header_bottom:header.bottom,viewport:[innerWidth,innerHeight],
                    scroll:[scrollY,document.body.scrollTop]};
            }""")
            data["scrolled_hits"].append(hit)
            save()
            assert hit["hit"],hit
            # The target must be wholly reachable below the sticky header.
            x,y,w,h=hit["rect"]
            vw,vh=hit["viewport"]
            assert x>=-1 and y>=hit["header_bottom"]-1 and x+w<=vw+1 and y+h<=vh+1,hit
            stop_geometry(page)
            # In scroll-required layouts visually bind each reached target
            # to an actual viewport capture, not just the final scroll offset.
            if data["layout"]=="flow":
                hit["screenshot"]=shot(page,f"{name}-target-{target_index:02d}")
                save()
        data["stop_scrolled"]=stop_geometry(page)
        data["screenshots"].append(shot(page,name+"-scrolled"))
        neutral()
        report["checks"][-1].update(data)
        save()
        page.evaluate("window.scrollTo(0,0);document.body.scrollTop=0")
        return data

    try:
        context=browser.new_context(viewport={"width":390,"height":844},has_touch=True)
        try:
            page=context.new_page()
            open_page(page)
            # Verify the actual import root and the bytes served by the
            # shared PiSD instance, not just the inherited version string.
            import pisd.app
            source=Path(pisd.app.__file__).resolve()
            assert source==Path(repo_root,"PiSD","pisd","app.py").resolve(),str(source)
            assets=[]
            for name,rel in (("v17_cockpit.js","js"),("v17_cockpit_shell.css","css")):
                url=page.evaluate("""name=>[...document.querySelectorAll('script[src],link[href]')]
                    .map(e=>e.src||e.href).find(u=>new URL(u).pathname.endsWith('/'+name))""",name)
                assert url,name
                response=page.request.get(url)
                file=Path(repo_root,"PiSD","pisd","web","static",rel,name)
                assert response.ok and response.body()==file.read_bytes(),name
                assets.append({"name":name,"source_sha256":hashlib.sha256(response.body()).hexdigest()})
            report["checks"].append({"case":"shared_source_parity","import_path":"PiSD/pisd/app.py","assets":assets})
            for width,height in ((390,844),(844,390)):
                page.set_viewport_size({"width":width,"height":height})
                layout(page,f"touch-{width}x{height}")
                page.evaluate("""()=>{window.__rs09Touch=null;
                    document.querySelector('#aiStopAll').addEventListener('pointerdown',e=>{
                        window.__rs09Touch={trusted:e.isTrusted,type:e.pointerType};
                    },{once:true});}""")
                stop(page,touch=True)
                assert page.evaluate("window.__rs09Touch")=={"trusted":True,"type":"touch"}
                report["checks"].append({"case":f"touch-stop-{width}x{height}","trusted":True,"neutral":True})
            page.set_viewport_size({"width":320,"height":240})
            layout(page,"fallback-320x240",flow=True)
            stop(page,touch=True)
        finally:
            context.close()

        # Native tab zoom via Chrome's tabs.setZoom, not CSS transform,
        # deviceScaleFactor or a guessed smaller viewport. Only a temporary
        # test extension and a fresh local browser profile are used.
        with tempfile.TemporaryDirectory(prefix="pisd-rs09-zoom-") as temp:
            root=Path(temp); extension=root/"extension"; extension.mkdir()
            (extension/"manifest.json").write_text(json.dumps({
                "manifest_version":3,"name":"PiSD isolated zoom qualification","version":"1.0",
                "permissions":["tabs"],"background":{"service_worker":"worker.js"}
            }),encoding="utf-8")
            (extension/"worker.js").write_text("chrome.runtime.onInstalled.addListener(()=>{});",encoding="utf-8")
            ctx=chromium.launch_persistent_context(str(root/"profile"),channel="chromium",
                headless=True,no_viewport=True,args=["--window-size=1280,900",
                    "--disable-extensions-except="+str(extension),"--load-extension="+str(extension)])
            try:
                worker=ctx.service_workers[0] if ctx.service_workers else ctx.wait_for_event("serviceworker",timeout=15000)
                page=ctx.pages[0] if ctx.pages else ctx.new_page()
                open_page(page)
                stop(page)
                baseline=layout(page,"zoom-100")
                for factor in (1.5,2,2.5,1):
                    result=worker.evaluate("""async ([origin,factor])=>{
                        const tabs=await chrome.tabs.query({url:origin+'/*'});
                        if(tabs.length!==1)throw Error('Expected one local tab: '+tabs.length);
                        await chrome.tabs.setZoom(tabs[0].id,factor);
                        return await chrome.tabs.getZoom(tabs[0].id);
                    }""",[origin,factor])
                    assert abs(result-factor)<.001,result
                    page.wait_for_function("""([dpr,width,factor])=>
                        Math.abs(devicePixelRatio/dpr-factor)<.05&&Math.abs(innerWidth*factor-width)<=3
                    """,arg=[baseline["dpr"],baseline["viewport"][0],factor],timeout=15000)
                    row=layout(page,f"zoom-{int(factor*100)}-after",flow=factor==2.5)
                    stop(page)
                    report["checks"].append({"case":"native_tab_zoom","factor":factor,
                        "browser_zoom_readback":result,"viewport":row["viewport"],"dpr":row["dpr"],"neutral":True})
                    save()
            finally:
                ctx.close()
        assert not report["errors"],report["errors"]
    except Exception as exc:
        report["errors"].append(str(exc))
        raise
    finally:
        save()
