"""Bounded capture and real Chromium controller/PiSD lifecycle evidence."""
import json
import os
import re
from pathlib import Path
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from playwright.sync_api import sync_playwright, expect
from werkzeug.serving import make_server
from test_frame_browser import ROOT, PiSDRuntime, create_control_app, free_port, eventually
from pisd_emulator.browser_observer import BrowserObserver


class ObserverTests(unittest.TestCase):
    def test_bounds_and_privacy(self):
        observer = BrowserObserver(8760, 5050, capacity=2)
        page = SimpleNamespace(url="http://127.0.0.1:8760/?secret=never-export")
        for origin in ("https://127.0.0.1:5050/", "http://127.0.0.1:5051/",
                       "http://evil.example/", "http://user@127.0.0.1:5050/"):
            observer.console(SimpleNamespace(page=page, location={"url": origin}, type="log"))
        self.assertEqual(observer.report()["total"], 0)
        for _ in range(3):
            observer.console(SimpleNamespace(page=page, location={"url": "http://127.0.0.1:5050/a?token=private"},
                                             type="warning", text="secret-value"))
        report = observer.report()
        self.assertEqual(report["total"], 3)
        self.assertEqual(report["dropped"], 1)
        self.assertEqual([e["sequence"] for e in report["events"]], [2, 3])
        self.assertTrue(all(e["scope"] == "pisd" for e in report["events"]))
        self.assertNotIn("secret-value", json.dumps(report))
        self.assertNotIn("token=private", json.dumps(report))

    def test_live_browser(self):
        evidence = Path(os.environ.get("PISD_BROWSER_OBSERVER_EVIDENCE", "emulator-browser-observer-evidence"))
        evidence.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory() as temp, patch.dict(os.environ, {"PISD_ACCESS_TOKEN": ""}):
            cp, pp = free_port(), free_port()
            while cp == pp:
                pp = free_port()
            control, pisd = f"http://127.0.0.1:{cp}", f"http://127.0.0.1:{pp}"
            runtime = PiSDRuntime(ROOT, workspace=Path(temp), port=pp, control_port=cp)
            server = make_server("127.0.0.1", cp, create_control_app(runtime), threaded=True)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            observer = BrowserObserver(cp, pp)
            try:
                with sync_playwright() as pw:
                    browser = pw.chromium.launch()
                    try:
                        context = browser.new_context(viewport={"width": 1440, "height": 900})
                        observer.attach(context)
                        page = context.new_page()
                        page.goto(control)
                        page.locator("#pisdPort").fill(str(pp))
                        page.locator("#startButton").click()
                        frame = page.frame_locator("#pisdFrame")
                        expect(frame.locator("body[data-pisd-v17='ai'][data-v17-unified='true'][data-pisd-v17-ready='true']")).to_be_visible(timeout=20000)
                        self.assertFalse(runtime.status()["hardware_enabled"])
                        self.assertFalse(runtime.status()["gpio_access"])
                        page.wait_for_function("document.querySelector('#cameraImage').naturalWidth > 0", timeout=20000)
                        # The default unified cockpit may acquire a neutral
                        # emulator lease, but must not start motion or AI.
                        ai = runtime._app.config["pisd_services"]["ai_drive"]
                        self.assertFalse(ai.status()["model_ready"])
                        self.assertFalse(ai.status()["running"])
                        self.assertFalse(ai.status()["drive_output_enabled"])
                        reason=frame.locator("#aiReadyReason")
                        expect(reason).to_have_text("Load a compatible AI model to drive.", timeout=15000)
                        expect(reason).to_have_attribute("data-v17-header-warning","false")
                        expect(frame.locator(".v17-readiness .pisd-readiness-reason")).to_have_css("clip-path","inset(50%)")
                        prediction = frame.get_by_role("button", name="AI prediction only — no motor control")
                        expect(prediction).to_be_enabled(timeout=15000)
                        requests = []
                        def collect_prediction_request(request):
                            if request.method == "POST" and request.url.split("?")[0].endswith(("/api/ai/predict-once", "/api/ai/start", "/api/control/manual")):
                                requests.append(request.url.split("?")[0])
                        page.context.on("request", collect_prediction_request)
                        try:
                            prediction.click()
                            expect(prediction).to_have_class(re.compile(r"\bv17-refused-glow\b"))
                            expect(prediction).to_have_attribute("aria-pressed", "false")
                            expect(prediction).to_have_attribute("title", re.compile("no AI model deployed"))
                            expect(prediction).to_have_css("background-color", "rgb(64, 33, 38)")
                            expect(prediction).to_have_css("color", "rgb(255, 98, 110)")
                            self.assertEqual(prediction.evaluate("el => getComputedStyle(el,'::after').animationName"), "v17-prediction-double-ripple")
                            self.assertEqual(prediction.evaluate("el => getComputedStyle(el,'::after').animationDuration"), "2s")
                            self.assertEqual(prediction.locator(".v17-prediction-icon").evaluate("el => getComputedStyle(el).animationName"), "v17-prediction-shake")
                            page.screenshot(path=str(evidence/"prediction-no-model-refused.png"), full_page=True)
                            expect(prediction).not_to_have_class(re.compile(r"\bv17-refused-glow\b"), timeout=3000)
                            self.assertEqual(requests, [])
                            self.assertFalse(ai.status()["running"])
                            self.assertFalse(ai.status()["drive_output_enabled"])
                            self.assertLess(abs(runtime.status()["engine"]["motor"]["left_intended"]), .001)
                            self.assertLess(abs(runtime.status()["engine"]["motor"]["right_intended"]), .001)
                        finally:
                            page.context.remove_listener("request", collect_prediction_request)
                        # Real popup in the no-model state. Outside dismissal
                        # must consume the click rather than replay it on a drive control.
                        panel = frame.locator("#v17AIOutputPanel")
                        opener = frame.locator("#v17AIOutputOpen")
                        backdrop = frame.locator("#v17AIOutputBackdrop")
                        for dismissal in ("outside", "escape", "toggle"):
                            opener.click()
                            expect(panel).to_be_visible()
                            expect(frame.locator("#v17AIOutputStatus")).to_have_text("Saved settings loaded.", timeout=15000)
                            expect(frame.locator("#v17PopupModelSelect")).to_be_disabled()
                            expect(frame.locator("#v17PopupModelLoad")).to_be_disabled()
                            expect(frame.locator("#v17PopupModelState")).to_have_text("No ready model")
                            expect(panel.locator("[data-output-mode]")).to_have_count(0)
                            self.assertEqual(panel.locator("[data-output-field]").evaluate_all("els=>els.map(e=>e.dataset.outputField)"), ["max_steering", "max_throttle", "fixed_throttle"])
                            expect(frame.locator("#aiStopAll")).to_be_visible()
                            if dismissal == "outside":
                                backdrop.click(position={"x": 8, "y": 8})
                            elif dismissal == "escape":
                                page.keyboard.press("Escape")
                            else:
                                opener.click()
                            expect(panel).to_be_hidden()
                            expect(backdrop).to_be_hidden()
                            expect(opener).to_have_attribute("aria-expanded", "false")
                            self.assertFalse(frame.locator("#v17CameraStage").evaluate("el=>el.inert"))
                            self.assertFalse(ai.status()["drive_output_enabled"])
                            self.assertLess(abs(runtime.status()["engine"]["motor"]["left_intended"]), .001)
                            self.assertLess(abs(runtime.status()["engine"]["motor"]["right_intended"]), .001)
                        scale_cases = []
                        for width, height in ((1440, 900), (768, 1024), (390, 844)):
                            page.set_viewport_size({"width": width, "height": height})
                            expect(frame.locator("body[data-pisd-v17='ai'][data-v17-unified='true'][data-pisd-v17-ready='true']")).to_be_visible()
                            stage = frame.locator("#v17CameraStage")
                            def geometry():
                                return stage.evaluate("""el=>{
                                    const vw=document.documentElement.clientWidth,vh=document.documentElement.clientHeight;
                                    const w=el.clientWidth,h=Math.max(0,vh-Math.ceil(document.querySelector('.v17-topbar').getBoundingClientRect().height));
                                    const clamp=v=>Math.max(0,Math.min(1,v));
                                    const ratio=.14+.04*Math.max(clamp((1280-vw)/256),clamp((650-vh)/170));
                                    const preferred=Math.max(44,Math.round(Math.min(w,h)*ratio));
                                    const style=getComputedStyle(el),size=parseFloat(style.getPropertyValue('--v17-icon-size'));
                                    const profile=ratio>=.1799?'compact':ratio<=.1401?'large':'transition';
                                    const gap=Math.max(6,Math.round(size*.18));
                                    const buttons=[...el.querySelectorAll('#v17CorridorControls > button,#v17UnifiedCaptureDock .v17-capture-button,#v17DrivingModeDock > button')].filter(b=>b.getClientRects().length);
                                    const header=[...document.querySelectorAll('.v17-topbar .mdrv-actions :is(.v17-settings-link,#v17AIOutputOpen,#aiStopAll)')].map(b=>{
                                        const r=b.getBoundingClientRect(),hit=document.elementFromPoint(r.x+r.width/2,r.y+r.height/2);
                                        return {id:b.id||'settings',width:r.width,height:r.height,hit:!!hit&&b.contains(hit),transform:getComputedStyle(b).transform,within:r.x>=0&&r.y>=0&&r.right<=innerWidth+1&&r.bottom<=innerHeight+1};
                                    });
                                    return {w,h,vw,vh,size,preferred,ratio,profile,actualProfile:el.dataset.v17SizingProfile,layout:el.dataset.v17ControlLayout,gap,actualGap:parseFloat(style.getPropertyValue('--v17-icon-gap')),buttons:buttons.map(b=>{const r=b.getBoundingClientRect();return [r.width,r.height]}),header};
                                }""")
                            def current_geometry():
                                g=geometry()
                                return (bool(g["buttons"]) and 44<=g["size"]<=g["preferred"]
                                        and g["profile"]==g["actualProfile"] and g["gap"]==g["actualGap"]
                                        and g["layout"] in ("aligned","stacked","flow")
                                        and all(abs(x-g["size"])<=1 and abs(y-g["size"])<=1
                                                for x,y in g["buttons"]))
                            try:
                                eventually(current_geometry)
                            except AssertionError as exc:
                                raise AssertionError(f"Responsive geometry did not settle: {geometry()}") from exc
                            result=geometry()
                            self.assertEqual(len(result["header"]),3,result)
                            for target in result["header"]:
                                self.assertGreaterEqual(target["width"],44,target)
                                self.assertGreaterEqual(target["height"],44,target)
                                self.assertTrue(target["hit"] and target["within"],target)
                                self.assertEqual(target["transform"],"none",target)
                            self.assertLessEqual(max(t["height"] for t in result["header"])-min(t["height"] for t in result["header"]),1,result)
                            scale_cases.append(result)
                            page.screenshot(path=str(evidence/f"workspace-{width}.png"), full_page=True)
                        (evidence/"cockpit-responsive-controls.json").write_text(json.dumps(scale_cases,indent=2),encoding="utf-8")
                        direct = context.new_page()
                        direct.goto(pisd + "/manual-drive")
                        expect(direct.locator("#manualDriveShell")).to_be_visible()
                        # Deliberate fixture events, not discovered application errors.
                        page.evaluate("console.warn('fixture-private-controller')")
                        direct.evaluate("console.error('fixture-private-pisd')")
                        direct.evaluate("setTimeout(() => { throw new Error('fixture-private-exception'); }, 0)")
                        direct.wait_for_timeout(750)
                        report = observer.report()
                        self.assertTrue(any(e["scope"] == "controller" and e["level"] == "warning" for e in report["events"]))
                        self.assertTrue(any(e["scope"] == "pisd" and e["kind"] == "console" and e["level"] == "error" for e in report["events"]))
                        self.assertTrue(any(e["scope"] == "pisd" and e["kind"] == "uncaught_exception" for e in report["events"]))
                        self.assertNotIn("fixture-private", json.dumps(report))
                        direct.close()
                        page.set_viewport_size({"width": 1440, "height": 900})
                        page.locator("#restartButton").click()
                        eventually(lambda: runtime.status()["generation"] >= 2)
                        expect(frame.locator("body[data-pisd-v17='ai'][data-v17-unified='true'][data-pisd-v17-ready='true']")).to_be_visible(timeout=20000)
                        page.locator("#stopButton").click()
                        eventually(lambda: not runtime.status()["running"])
                        self.assertFalse(runtime.status()["hardware_enabled"])
                        self.assertLess(abs(runtime.status()["engine"]["motor"]["left_intended"]), .001)
                        self.assertLess(abs(runtime.status()["engine"]["motor"]["right_intended"]), .001)
                        report = observer.report()
                        report["qualification"] = {"fixture_events_injected": True, "viewport_widths": [1440, 768, 390],
                                                   "runtime_stopped": True, "physical_hardware": False}
                        (evidence/"browser-observer.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
                    finally:
                        browser.close()
            finally:
                runtime.close()
                server.shutdown()
                server.server_close()
                thread.join(timeout=5)


if __name__ == "__main__":
    unittest.main(verbosity=2)
