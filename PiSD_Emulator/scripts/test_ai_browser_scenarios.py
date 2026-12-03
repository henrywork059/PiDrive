"""Real AI page, real recording download, relocated piTrainer import and fault recovery."""
import hashlib
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from urllib.parse import urlencode
from unittest.mock import patch

from test_scenarios import ROOT, PiSDRuntime, create_control_app, free_port, wait, zero
from playwright.sync_api import sync_playwright, expect
from PIL import Image
from v17_m02_browser_ai_probe import exercise_v17_ai, wait_for_route_callbacks

sys.path.insert(0, str(ROOT / "piTrainer"))
from piTrainer.services.data.session_service import list_sessions
from piTrainer.services.data.record_loader_service import load_records_dataframe

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def assert_retained_visual_stop(page, runtime, ai, button, guide):
    """Exercise pending red STOP and fresh visual-only sampling, never motion."""
    old_epoch=ai.status()["manual_visual_epoch"]
    held=[]
    requests=[]
    def hold_control(route):
        held.append((route,route.fetch()))
    def observe(request):
        if request.method=="POST" and request.url.endswith((
            "/api/ai/predict-once","/api/ai/start","/api/control/manual",
            "/api/ai/manual-throttle","/api/v17/authority/claim"
        )):
            requests.append(request.url)
    page.on("request",observe)
    page.route("**/api/control/stop",hold_control)
    try:
        page.locator("#aiStopAll").click()
        wait_for_route_callbacks(page,held,timeout_s=10)
        route,stopped=held.pop()
        data=stopped.json()
        assert stopped.ok and data["ok"],data
        assert data["ai"]["running"] is False and data["ai"]["drive_output_enabled"] is False,data
        assert data["motor"]["manual_lease_active"] is False,data
        assert all(abs(float(data["motor"].get(k,1)))<=1e-6 for k in
                   ("last_intended_left","last_intended_right","last_left","last_right")),data
        expect(page.locator("body")).to_have_attribute("data-pisd-v17-transition","pending")
        expect(button).to_have_attribute("aria-pressed","true")
        expect(button).to_have_attribute("data-v17-prediction-motion","idle")
        expect(button).to_have_attribute("aria-busy","false")
        expect(guide).to_be_hidden()
        assert guide.locator("path").evaluate_all("els=>els.every(e=>!e.getAttribute('d'))")
        expect(page.locator(".v17-corridor-lighting[data-corridor-kind='visual']")).to_be_hidden()
        assert zero(runtime) and not ai.status()["running"] and not ai.status()["drive_output_enabled"]
        requests.clear()
        # Below the unchanged five-second STOP acknowledgement timeout,
        # retain the original 1.8-second no-request observation window.
        page.wait_for_timeout(1800)
        assert requests==[],requests
        with page.expect_response(lambda r:r.url.endswith("/api/ai/predict-once") and
                                  r.request.method=="POST",timeout=15000) as sampled:
            route.fulfill(response=stopped)
        result=sampled.value.json()
        assert result.get("ok") and result.get("visual_only") is True,result
        assert result["manual_visual_epoch"]>old_epoch,result
        assert result["manual_visual_epoch"]==ai.status()["manual_visual_epoch"],result
        expect(page.locator("body")).to_have_attribute("data-pisd-v17-transition","confirmed")
        expect(button).to_have_attribute("aria-pressed","true")
        expect(button).to_have_attribute("data-v17-manual-prediction","shown")
        expect(guide).to_be_visible()
        assert zero(runtime) and not ai.status()["running"] and not ai.status()["drive_output_enabled"]
        assert runtime._app.config["pisd_authority_fence"].token is None
        assert requests and all(r.endswith("/api/ai/predict-once") for r in requests),requests
        return {"pending_requests":0,"prior_epoch":old_epoch,"fresh_epoch":result["manual_visual_epoch"],
                "fresh_source_frame_seq":result["source_frame_seq"],"retained_visual_only":True,
                "neutral":True,"authority_absent":True}
    finally:
        page.unroute("**/api/control/stop",hold_control)
        page.remove_listener("request",observe)


class AIBrowserScenario(unittest.TestCase):
    def test_isolated_persistent_recovery_and_three_modes(self):
        """Actual shared PiSD, real browser, virtual output only.

        The fixed D02 profile must meet its existing deadline; do not widen
        the budget or convert a failed timing case to a skip.
        """
        import tensorflow as tf
        evidence = Path(os.environ.get("PISD_EMULATOR_EVIDENCE", "emulator-scenario-evidence")).resolve()
        evidence.mkdir(parents=True, exist_ok=True)
        report = {"revision": os.environ.get("GITHUB_SHA"), "hardware_enabled": False,
                  "cases": [], "screenshots": {}}
        target = evidence/"ai03-persistent-recovery.json"
        def record(name, **fields):
            report["cases"].append({"case": name, **fields})
            target.write_text(json.dumps(report, indent=2), encoding="utf-8")
        with tempfile.TemporaryDirectory() as temp, patch.dict(os.environ, {"PISD_ACCESS_TOKEN": ""}):
            workspace = Path(temp)/"workspace"
            port, control_port = free_port(), free_port()
            while port == control_port:
                control_port = free_port()
            runtime = PiSDRuntime(ROOT, workspace=workspace, port=port, control_port=control_port,
                                   qualify_unified_ai_watchdog=True)
            url = f"http://127.0.0.1:{port}"
            ack = {"safety_ack": True, "enable_motor_output": True}
            try:
                runtime.start()
                # Real supported steering model, not fabricated inference or
                # synthetic bytes. Constant bias is safe only in this virtual fixture.
                class SteeringFixture(tf.Module):
                    @tf.function(input_signature=[tf.TensorSpec([1,32,32,3], tf.float32)])
                    def infer(self, image):
                        mean = tf.reduce_mean(image, axis=[1,2,3])*0.0
                        return tf.stack([mean+.05, mean+.3], axis=1)
                fixture = SteeringFixture()
                converter = tf.lite.TFLiteConverter.from_concrete_functions([fixture.infer.get_concrete_function()], fixture)
                (workspace/"models"/"ai03_fixture.tflite").write_bytes(converter.convert())
                with sync_playwright() as playwright:
                    browser = playwright.chromium.launch()
                    page = browser.new_page(viewport={"width": 1280, "height": 800})
                    errors = []
                    page.on("pageerror", lambda exc: errors.append(str(exc)))
                    def status():
                        response = page.request.get(url+"/api/ai/status")
                        self.assertTrue(response.ok)
                        return response.json()
                    def recovery():
                        return status()["isolated_actuator_recovery"]
                    def payload(state):
                        return {**{key:state[key] for key in ("fault_generation","output_generation","recovery_session","journal_session")}, "confirm":True}
                    def shot(name):
                        p = evidence/("ai03-"+name+".png")
                        page.screenshot(path=str(p), full_page=True)
                        report["screenshots"][p.name] = digest(p)
                        target.write_text(json.dumps(report,indent=2),encoding="utf-8")
                    def recover_browser():
                        button = page.locator("#v17RecoverActuator")
                        expect(button).to_be_visible(timeout=15000)
                        expect(button).to_be_enabled(timeout=15000)
                        page.once("dialog", lambda dialog: dialog.accept())
                        with page.expect_response(lambda r:r.url.endswith("/api/safety/actuator-recover") and r.request.method=="POST") as result:
                            button.click()
                        self.assertTrue(result.value.ok, result.value.json())
                        self.assertFalse(result.value.json()["journal_blocked"])
                        expect(button).to_be_hidden(timeout=15000)
                        self.assertFalse(status()["ai"]["drive_output_enabled"])
                        self.assertTrue(zero(runtime))
                        self.assertIsNone(runtime._app.config["pisd_authority_fence"].token)
                    try:
                        page.goto(url+"/drive")
                        expect(page.locator("#aiPreviewFrame")).to_have_attribute("data-preview-mode","live",timeout=15000)
                        self.assertTrue(recovery()["journal_blocked"])
                        self.assertEqual(page.request.post(url+"/api/v17/authority/claim",data=ack).status,423)
                        self.assertTrue(page.request.post(url+"/api/control/stop",data={}).ok)
                        self.assertTrue(recovery()["journal_blocked"])
                        shot("initial-recovery")
                        recover_browser()
                        record("missing_state_refused_and_explicit_recovery")
                        self.assertEqual(page.request.post(url+"/api/v17/authority/claim",data={"virtual_ready":True}).status,403)
                        loaded = page.request.post(url+"/api/ai/load-model",data={"model_id":"ai03_fixture.tflite"})
                        self.assertTrue(loaded.ok,loaded.json())
                        self.assertTrue(loaded.json()["ai"]["model_ready"])
                        # Existing fixed test profile. No production deadline or
                        # altered existing timing thresholds.
                        configured = page.request.post(url+"/api/ai/config",data={"update_hz":20.0})
                        self.assertTrue(configured.ok,configured.json())
                        # The prior candidate correctly hid the short .22-throttle
                        # trajectory outside the default camera frustum. Use a
                        # visible calibration ONLY for this isolated visual check;
                        # retain the pinned model, motor profile and watchdog.
                        original_physical=status()["settings"]["manual_drive"]["physical_overlay"]
                        visible_physical={**original_physical,"camera_height":.12,"pitch":30.0,"forward_offset":0.0,"lookahead":6.0}
                        saved=page.request.post(url+"/api/settings",data={"manual_drive":{"physical_overlay":visible_physical}})
                        self.assertTrue(saved.ok,saved.json())
                        self.assertEqual(saved.json()["settings"]["manual_drive"]["physical_overlay"],visible_physical)
                        command_guide=page.locator("#aiOverlayToggle")
                        if command_guide.get_attribute("aria-pressed")!="true":
                            command_guide.click()
                        expect(command_guide).to_have_attribute("aria-pressed","true")
                        corridor=page.locator('.v17-corridor-lighting[data-corridor-kind="physical"]')
                        def check_driving_corridor():
                            expect(corridor).to_have_attribute("data-corridor-tone","dual",timeout=15000)
                            expect(corridor).to_have_attribute("data-corridor-state","active")
                            expect(corridor).to_have_attribute("data-corridor-wave","ready")
                            expect(corridor).to_have_attribute("data-corridor-left","ready")
                            expect(corridor).to_have_attribute("data-corridor-right","ready")
                            if not page.evaluate("matchMedia('(prefers-reduced-motion: reduce)').matches || matchMedia('(forced-colors: active)').matches"):
                                expect(corridor).to_be_visible()
                                self.assertTrue(corridor.evaluate("""el=>{
                                    const base=el.previousElementSibling;
                                    const a=base.getBoundingClientRect(),b=el.getBoundingClientRect();
                                    const c=el.querySelector('[data-color="teal"]'),d=el.querySelector('[data-color="amber"]');
                                    const matrix=base.getScreenCTM(),sx=Math.hypot(matrix.a,matrix.b),sy=Math.hypot(matrix.c,matrix.d);
                                    const filters=[["ambient",4],["core",.8],["breath",3.5],["wave",6],["wave-core",3]];
                                    const normalized=filters.every(([name,px])=>{
                                        const filter=el.querySelector('filter[id$="-blur-'+name+'"] feGaussianBlur');
                                        const [x,y]=filter.getAttribute('stdDeviation').split(' ').map(Number);
                                        return Math.abs(x*sx-px)<.01&&Math.abs(y*sy-px)<.01;
                                    });
                                    return el.dataset.corridorBlur==='screen'&&normalized&&['x','y','width','height'].every(k=>Math.abs(a[k]-b[k])<1)&&
                                        Math.abs(parseFloat(el.style.getPropertyValue('--v17-corridor-strength'))-
                                        Number(base.querySelector('[data-physical="left"]').style.opacity)*.5)<.001&&
                                        [c,d].every(g=>getComputedStyle(g).display!=='none'&&
                                          ['left','right'].every(side=>[...g.querySelectorAll('path[data-side="'+side+'"]')].every(p=>p.getAttribute('d')===base.querySelector('[data-physical="'+side+'"]').getAttribute('d'))))&&
                                        getComputedStyle(c.querySelector('.v17-corridor-wave')).animationName==='v17-corridor-wave'&&
                                        getComputedStyle(c.querySelector('.v17-corridor-wave')).animationDuration==='5s'&&
                                        getComputedStyle(d.querySelector('.v17-corridor-wave')).animationDelay==='-2.5s'&&
                                        getComputedStyle(el.querySelector('.v17-corridor-surface-pulse')).animationName==='v17-corridor-breathe'&&
                                        getComputedStyle(el.querySelector('.v17-corridor-surface-pulse')).animationDuration==='4s'&&
                                        [c,d].every(g=>[...g.querySelectorAll('.v17-corridor-edge-breath')].every(e=>getComputedStyle(e).animationDuration==='4s'||getComputedStyle(e).display==='none'))&&
                                        [c,d].every(g=>{
                                            const wave=g.querySelector('.v17-corridor-wave');
                                            return wave.localName==='path'&&[wave,g.querySelector('.v17-corridor-wave-core')].every(e=>e.getAnimations().some(animation=>{
                                                const keys=animation.effect.getKeyframes(),timing=animation.effect.getTiming();
                                                return keys.length===25&&keys.every(k=>typeof k.d==='string')&&keys[0].d!==keys[12].d&&keys[12].d!==keys[24].d&&
                                                    timing.duration===5000&&timing.delay===(g.dataset.color==='amber'?-2500:0);
                                            }));
                                        })&&(()=>{
                                            const active=[...el.querySelectorAll('.v17-corridor-particle:not([hidden])')];
                                            if(active.length!==6)return false;
                                            const starts=[];
                                            for(let k=0;k<3;k++){
                                                const left=c.querySelector('.v17-corridor-particle[data-side="left"][data-pair="'+k+'"]');
                                                const right=d.querySelector('.v17-corridor-particle[data-side="right"][data-pair="'+k+'"]');
                                                if(left.hasAttribute('hidden')||right.hasAttribute('hidden'))return false;
                                                for(const particle of [left,right]){
                                                    if(particle.querySelectorAll('.v17-corridor-particle-trail').length!==4)return false;
                                                    for(const path of particle.querySelectorAll('path')){
                                                        const animation=path.getAnimations().find(a=>a.effect.getKeyframes().some(f=>f.d));
                                                        if(!animation)return false;
                                                        const keys=animation.effect.getKeyframes(),t=animation.effect.getTiming();
                                                        if(keys.length!==49||keys[0].d===keys[24].d||keys[24].d===keys[48].d||
                                                           t.duration!==2500||Math.abs(t.delay+2500*k/3)>.01||t.easing!=='linear')return false;
                                                        starts.push(animation.startTime);
                                                    }
                                                }
                                            }
                                            return starts.every(s=>s!==null&&Math.abs(s-starts[0])<.1);
                                        })();
                                }"""))
                        for mode in ("steering_and_throttle","steering_only","steering_manual_throttle"):
                            selected = page.locator('[data-drive-mode="'+mode+'"]')
                            expect(selected).to_be_enabled(timeout=15000)
                            selected.click()
                            expect(selected).to_have_attribute("aria-pressed","true",timeout=15000)
                            if not page.evaluate("matchMedia('(prefers-reduced-motion: reduce)').matches || matchMedia('(forced-colors: active)').matches"):
                                expect(selected.locator('.v17-mode-particle')).to_have_count(2)
                                expect(selected.locator('.v17-mode-particle-teal')).to_have_css('animation-name','v17-active-outline-light')
                                expect(selected.locator('.v17-mode-particle-amber')).to_have_css('animation-delay','-1.25s')
                                expect(selected.locator('.v17-mode-particle-teal')).to_have_css('animation-duration','2.5s')
                                expect(selected.locator('.v17-mode-rim-particle')).to_have_count(2)
                                expect(selected.locator('.v17-mode-rim-teal')).to_have_css('animation-name','v17-active-outline-light')
                                expect(selected.locator('.v17-mode-rim-amber')).to_have_css('animation-delay','-1.25s')
                                expect(selected.locator('.v17-mode-rim-teal')).to_have_css('animation-duration','2.5s')
                                self.assertTrue(selected.evaluate("""el=>{
                                    const rim=el.querySelector('.v17-mode-rim'),a=el.querySelector('.v17-mode-particle-teal'),b=rim.querySelector('.v17-mode-rim-teal');
                                    return getComputedStyle(rim).maskImage!=='none'&&getComputedStyle(rim).opacity==='1'&&
                                        Math.abs(b.getBoundingClientRect().width/a.getBoundingClientRect().width-2/3)<.02;
                                }"""))
                            current = status()["ai"]
                            self.assertEqual(current["qualification_watchdog"]["budget_ns"],200_000_000)
                            self.assertEqual(current["qualification_watchdog"]["state"],"armed")
                            if mode=="steering_manual_throttle":
                                self.assertTrue(zero(runtime))
                                throttle=page.locator("#v17ManualThrottlePad")
                                expect(throttle).to_be_visible()
                                throttle.focus()
                                page.keyboard.down("ArrowUp")
                                try:
                                    wait(lambda:not zero(runtime))
                                    check_driving_corridor()
                                finally:
                                    page.keyboard.up("ArrowUp")
                                wait(lambda:zero(runtime))
                                self.assertTrue(status()["ai"]["drive_output_enabled"])
                            else:
                                wait(lambda:not zero(runtime))
                                check_driving_corridor()
                            shot("active-light-"+mode)
                            record("isolated_mode",mode=mode)
                        shot("manual-release")
                        page.locator("#aiStopAll").click()
                        expect(page.locator("#v17DrivingModeDock [aria-pressed='true']")).to_have_count(0,timeout=15000)
                        expect(corridor).to_be_hidden()
                        self.assertTrue(page.locator("#v17DrivingModeDock .v17-mode-particle").evaluate_all(
                            "els=>els.length===6&&els.every(el=>getComputedStyle(el).animationName==='none'&&getComputedStyle(el).opacity==='0')"))
                        self.assertTrue(page.locator("#v17DrivingModeDock .v17-mode-rim-particle").evaluate_all(
                            "els=>els.length===6&&els.every(el=>getComputedStyle(el).animationName==='none'&&getComputedStyle(el).opacity==='0')"))
                        wait(lambda:zero(runtime) and not status()["ai"]["drive_output_enabled"])
                        self.assertFalse(recovery()["journal_blocked"])
                        restored=page.request.post(url+"/api/settings",data={"manual_drive":{"physical_overlay":original_physical}})
                        self.assertTrue(restored.ok,restored.json())
                        self.assertEqual(restored.json()["settings"]["manual_drive"]["physical_overlay"],original_physical)
                        # Stop retained visual sampling explicitly before claiming
                        # a separate manual session; no implicit driving restart.
                        prediction=page.get_by_role("button",name="AI prediction only — no motor control")
                        if prediction.get_attribute("aria-pressed")=="true":
                            prediction.click()
                        wait(lambda:status()["ai"]["visual_prediction_active"] is False)
                        token_response=page.request.post(url+"/api/v17/authority/claim",data=ack)
                        self.assertTrue(token_response.ok,token_response.json())
                        token=token_response.json()["authority_token"]
                        headers={"X-PiSD-V17":"1","X-PiSD-Authority":token,"X-PiSD-Sequence":"1"}
                        moved=page.request.post(url+"/api/control/manual",data={**ack,"steering":0,"throttle":.2},headers=headers)
                        self.assertTrue(moved.ok,moved.json())
                        self.assertFalse(zero(runtime))
                        # No renewals: independent authority expiry must stop
                        # the virtual sink and persist the unresolved latch.
                        wait(lambda:recovery()["journal_blocked"] and zero(runtime))
                        old=payload(recovery())
                        # Wait for the actual cockpit readback, not merely the
                        # server-side latch; preserve the original neutral check.
                        expect(page.locator("#v17RecoverActuator")).to_be_visible(timeout=15000)
                        notice=page.locator("#v17DrivingModeStatus:not(.v17-visually-hidden)")
                        expect(notice).to_be_visible()
                        expect(notice).to_contain_text(recovery()["journal_reason"])
                        for mode_button in page.locator("#v17DrivingModeDock [data-drive-mode]").all():
                            expect(mode_button).to_be_disabled()
                        self.assertTrue(zero(runtime))
                        shot("fault-latched")
                        record("expiry_visible_recovery_inhibition", neutral=True, mode_buttons_disabled=True)
                        # Combined AIM/RS qualification: the new recovery
                        # control and STOP must remain reachable together at
                        # the exceptional responsive sizes. Never recover or
                        # claim merely as a consequence of a resize.
                        original_viewport=page.viewport_size
                        inspect_header="""()=>{
                            const result={viewport:[innerWidth,innerHeight],
                                scrollWidth:Math.max(document.body.scrollWidth,document.documentElement.scrollWidth),
                                controls:[]};
                            for(const selector of ["#v17RecoverActuator","#aiStopAll"]){
                                const el=document.querySelector(selector);
                                if(!el)return null;
                                const r=el.getBoundingClientRect();
                                const hit=document.elementFromPoint(r.x+r.width/2,r.y+r.height/2);
                                result.controls.push({selector,rect:[r.x,r.y,r.width,r.height],
                                    hit:!!hit&&el.contains(hit),disabled:el.disabled});
                            }
                            return result;
                        }"""
                        reachable="""data=>data&&data.scrollWidth<=data.viewport[0]+1&&
                            data.controls.every(({rect:[x,y,w,h],hit,disabled})=>
                            hit&&!disabled&&w>=44&&h>=44&&x>=-1&&y>=-1&&
                            x+w<=data.viewport[0]+1&&y+h<=data.viewport[1]+1)"""
                        try:
                            for width,height in ((390,844),(844,390),(320,240)):
                                page.set_viewport_size({"width":width,"height":height})
                                page.evaluate("window.scrollTo(0,0);document.body.scrollTop=0")
                                page.wait_for_function(f"()=>({reachable})(({inspect_header})())",timeout=15000)
                                geometry=page.evaluate(inspect_header)
                                expect(notice).to_be_visible()
                                expect(notice).to_contain_text(recovery()["journal_reason"])
                                for mode_button in page.locator("#v17DrivingModeDock [data-drive-mode]").all():
                                    expect(mode_button).to_be_disabled()
                                self.assertTrue(recovery()["journal_blocked"])
                                self.assertTrue(zero(runtime))
                                self.assertIsNone(runtime._app.config["pisd_authority_fence"].token)
                                p=evidence/f"ai03-fault-responsive-{width}x{height}.png"
                                page.screenshot(path=str(p))
                                report["screenshots"][p.name]=digest(p)
                                record("responsive_recovery_inhibition",geometry=geometry,neutral=True)
                        finally:
                            page.set_viewport_size(original_viewport)
                        # Bind stale recovery request to the last actual
                        # pre-restart state, after any resize-induced STOP.
                        old=payload(recovery())
                        runtime.restart()
                        page.goto(url+"/drive")
                        expect(page.locator("#aiPreviewFrame")).to_have_attribute("data-preview-mode","live",timeout=15000)
                        self.assertTrue(recovery()["journal_blocked"])
                        self.assertTrue(zero(runtime))
                        self.assertEqual(page.request.post(url+"/api/safety/actuator-recover",data=old).status,409)
                        self.assertTrue(recovery()["journal_blocked"])
                        shot("restart-latched")
                        recover_browser()
                        record("expiry_restart_stale_recovery_refused")
                        runtime.restart()
                        page.goto(url+"/drive")
                        expect(page.locator("#aiPreviewFrame")).to_have_attribute("data-preview-mode","live",timeout=15000)
                        self.assertFalse(recovery()["journal_blocked"])
                        self.assertIsNone(runtime._app.config["pisd_authority_fence"].token)
                        self.assertTrue(zero(runtime))
                        record("clean_restart_no_automatic_authority")
                        self.assertFalse(errors, errors)
                    finally:
                        browser.close()
            finally:
                runtime.close()

    def test_actual_ai_page_and_relocated_trainer_import(self):
        import tensorflow as tf
        import numpy as np
        evidence = Path(os.environ.get("PISD_EMULATOR_EVIDENCE", "emulator-scenario-evidence")).resolve()
        evidence.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory() as temp, patch.dict(os.environ, {"PISD_ACCESS_TOKEN": ""}):
            workspace = Path(temp) / "workspace"
            (workspace / "models").mkdir(parents=True)
            inputs = tf.keras.Input((32,32,3))
            x = tf.keras.layers.GlobalAveragePooling2D()(inputs)
            outputs = tf.keras.layers.Dense(2, kernel_initializer="zeros",
                bias_initializer=tf.keras.initializers.Constant([.05,.8]))(x)
            fixture = workspace / "models" / "browser_fixture.keras"
            tf.keras.Model(inputs, outputs).save(fixture)
            port, control_port = free_port(), free_port()
            while port == control_port:
                control_port = free_port()
            runtime = PiSDRuntime(ROOT, workspace=workspace, port=port, control_port=control_port)
            controller = create_control_app(runtime).test_client()
            origin = f"http://127.0.0.1:{control_port}"
            url = f"http://127.0.0.1:{port}"
            screenshots = {}
            def shot(page, name):
                path = evidence / (name + ".png")
                page.screenshot(path=str(path), full_page=True)
                screenshots[name] = digest(path)
            try:
                runtime.start()
                services = runtime._app.config["pisd_services"]
                camera, motor, ai, recorder = (services[k] for k in ("camera","motor","ai_drive","recording"))
                self.assertFalse(motor.hardware_enabled)
                with sync_playwright() as pw:
                    browser = pw.chromium.launch()
                    try:
                        page = browser.new_page(viewport={"width":1440,"height":1000})
                        page_errors = []
                        page.on("pageerror", lambda exc: page_errors.append(str(exc)))
                        page.goto(url + "/ai-mode")
                        expect(page.locator("#aiModeShell")).to_be_visible()
                        expect(page.locator("#aiModelSelect option[value='browser_fixture.keras']")).to_have_count(1, timeout=15000)
                        page.locator("#aiModelSelect").select_option("browser_fixture.keras")
                        with page.expect_response(lambda res: res.url.endswith("/api/ai/load-model") and res.request.method=="POST", timeout=30000) as loaded:
                            page.locator("#aiLoadModel").click()
                        self.assertTrue(loaded.value.json()["ok"])
                        wait(lambda: ai.status()["model_ready"])
                        page.locator("#aiLive").click()
                        expect(page.locator("#aiPreviewFrame")).to_have_attribute("data-preview-mode", "live", timeout=15000)
                        page.locator("#aiStartPreview").click()
                        wait(lambda: ai.status()["mode"]=="preview" and ai.status()["last_prediction_at_utc"])
                        self.assertTrue(zero(runtime))
                        shot(page, "ai-preview")
                        page.locator("#aiStop").click()
                        wait(lambda: not ai.status()["running"])
                        page.locator("#aiEnableMotor").uncheck()
                        with page.expect_response(lambda res: res.url.endswith("/api/ai/start") and res.request.method=="POST") as rejected:
                            page.locator("#aiStartDrive").click()
                        self.assertFalse(rejected.value.json()["ok"])
                        self.assertTrue(zero(runtime))
                        page.locator("#aiEnableMotor").check()
                        before, seq, _, _ = camera.get_jpeg_frame_info()
                        page.locator("#aiStartDrive").click()
                        wait(lambda: ai.status()["mode"]=="drive" and not zero(runtime))
                        wait(lambda: abs(runtime.engine.snapshot()["vehicle"]["y_m"]) > .05)
                        status = ai.status()
                        self.assertAlmostEqual(status["last_raw_prediction"]["throttle"], .8, places=4)
                        self.assertLessEqual(abs(status["last_safe_command"]["throttle"]),status["safety_layer"]["max_throttle"]+1e-6)
                        self.assertGreater(status["last_frame_seq"],seq)
                        self.assertNotEqual(camera.get_jpeg_frame_info()[0],before)
                        motion = runtime.engine.snapshot()
                        page.locator("#aiRecordToggle").click()
                        wait(lambda: recorder.status()["running"] and recorder.status()["frame_count"] >= 4)
                        session = Path(recorder.status()["active_session"]["session_dir"])
                        shot(page, "ai-recording")
                        page.locator("#aiRecordToggle").click()
                        wait(lambda: not recorder.status()["running"])
                        labels = [json.loads(l) for l in (session/"labels.jsonl").read_text().splitlines()]
                        query = urlencode({"kind":"recording","id":session.relative_to(workspace/"recordings").as_posix()})
                        result = page.request.get(url+"/api/recording/download.zip?"+query)
                        self.assertEqual(result.status,200)
                        downloaded = result.body()
                        archive_path = evidence/"recording.zip"
                        archive_path.write_bytes(downloaded)
                        imported = Path(temp)/"relocated"
                        imported.mkdir()
                        with zipfile.ZipFile(io.BytesIO(downloaded)) as archive:
                            self.assertIsNone(archive.testzip())
                            archive.extractall(imported)
                        names = list_sessions(imported)
                        self.assertEqual(len(names),1,names)
                        frame = load_records_dataframe(imported,names)
                        self.assertEqual(len(frame),len(labels))
                        saved_physical = page.request.get(url+"/api/settings").json()["settings"]["manual_drive"]["physical_overlay"]
                        for label, imported_overlay in zip(labels, frame["overlay_settings"]):
                            self.assertEqual(label["overlay_settings"]["physical_overlay"], saved_physical)
                            self.assertEqual(imported_overlay["physical_overlay"], saved_physical)
                        np.testing.assert_allclose(frame["steering"],[l["steering"] for l in labels],atol=1e-6,rtol=0)
                        np.testing.assert_allclose(frame["throttle"],[l["throttle"] for l in labels],atol=1e-6,rtol=0)
                        self.assertEqual(frame["source_frame_seq"].tolist(),[l["source_frame_seq"] for l in labels])
                        imported_hashes = []
                        for label, image_path in zip(labels,frame["abs_image"]):
                            path = Path(image_path)
                            self.assertTrue(path.is_relative_to(imported))
                            self.assertEqual(digest(path),digest(session/label["frame"]))
                            with Image.open(path) as image:
                                image.verify()
                            imported_hashes.append(digest(path))
                        self.assertEqual(controller.post("/api/scenarios/camera-fault",base_url=origin,json={"active":True}).status_code,200)
                        wait(lambda: ai.status()["camera_frame_fault_latched"] and zero(runtime) and not ai.status()["running"])
                        shot(page,"ai-camera-fault")
                        self.assertEqual(controller.post("/api/scenarios/camera-fault",base_url=origin,json={"active":False}).status_code,200)
                        stale_seq = camera.get_jpeg_frame_info()[1]
                        wait(lambda: camera.get_jpeg_frame_info()[1]>stale_seq)
                        self.assertTrue(ai.status()["camera_frame_fault_latched"])
                        page.once("dialog", lambda dialog: dialog.accept())
                        page.locator("#aiSafetyRearm").click()
                        wait(lambda: not ai.status()["camera_frame_fault_latched"])
                        self.assertTrue(zero(runtime))
                        page.locator("#aiEnableMotor").check()
                        page.locator("#aiStartDrive").click()
                        wait(lambda: ai.status()["mode"]=="drive" and not zero(runtime))
                        page.locator("#aiStopAll").click()
                        wait(lambda: not ai.status()["running"] and zero(runtime))
                        page.wait_for_timeout(1200)
                        self.assertTrue(zero(runtime))
                        shot(page,"ai-stopped")
                        self.assertFalse(page_errors,page_errors)
                        report={"fixture_sha256":digest(fixture),"recording_zip_sha256":digest(archive_path),
                            "source_frame_sequences":[l["source_frame_seq"] for l in labels],
                            "imported_rows":len(frame),"image_sha256":imported_hashes,
                            "raw_prediction":status["last_raw_prediction"],"safe_command":status["last_safe_command"],
                            "motor_output":status["last_motor_output"],"vehicle":motion["vehicle"],
                            "screenshots":screenshots,"page_errors":page_errors,
                            "scope":"deterministic virtual integration, not model accuracy or physical acceptance"}
                        (evidence/"report.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
                        # Exercise the actual simplified model popup with a
                        # second real Keras model ID, then restore the fixture
                        # selection for the pre-existing downstream scenarios.
                        second = fixture.with_name("browser_popup_fixture.keras")
                        shutil.copyfile(fixture, second)
                        page.goto(url+"/drive?mode=ai",wait_until="domcontentloaded")
                        expect(page.locator("body")).to_have_attribute("data-v17-unified","true")
                        page.locator("#v17AIOutputOpen").click()
                        expect(page.locator("#v17AIOutputStatus")).to_have_text("Saved settings loaded.",timeout=20000)
                        popup=page.locator("#v17AIOutputPanel")
                        expect(popup.locator("[data-output-mode]")).to_have_count(0)
                        select=popup.locator("#v17PopupModelSelect")
                        load=popup.locator("#v17PopupModelLoad")
                        prior_limits=page.request.get(url+"/api/settings").json()["settings"]["ai_mode"]
                        for model_id in (second.name,fixture.name):
                            select.select_option(model_id)
                            with page.expect_response(lambda response:response.request.method=="POST" and response.url.endswith("/api/ai/load-model"),timeout=60000) as loaded:
                                load.click()
                            self.assertTrue(loaded.value.json()["ok"])
                            self.assertTrue(loaded.value.json()["saved"])
                            expect(page.locator("#v17AIOutputStatus")).to_have_text("Model loaded and selection saved.",timeout=20000)
                            expect(page.locator("#v17PopupModelState")).to_have_text("Ready: "+model_id)
                            saved=page.request.get(url+"/api/settings").json()["settings"]["ai_mode"]
                            self.assertEqual(saved,{**prior_limits,"model_id":model_id})
                            self.assertTrue(ai.status()["model_ready"])
                            self.assertEqual(ai.status()["model_id"],model_id)
                            self.assertFalse(ai.status()["running"])
                            self.assertFalse(ai.status()["drive_output_enabled"])
                            self.assertTrue(zero(runtime))
                            shot(page,"popup-model-"+model_id.replace(".keras",""))
                        page.keyboard.press("Escape")
                        expect(popup).to_be_hidden()
                        self.assertTrue(zero(runtime))
                        # Preserve the original scenario evidence and run the
                        # new V17 gate using its already qualified real model.
                        exercise_v17_ai(page,runtime,controller,url,origin,evidence,
                                        os.environ.get("GITHUB_SHA"))
                        # M07: real Manual prediction, isolated from the shared
                        # AI state and from actual motor/recording labels.
                        page.goto(url+"/drive?mode=manual",wait_until="domcontentloaded")
                        expect(page.locator("body")).to_have_attribute("data-pisd-v17-ready","true")
                        expect(page.locator("#aiLive")).to_have_count(0)
                        expect(page.locator("#aiPreviewFrame")).to_have_attribute("data-preview-mode","live")
                        expect(page.locator("body")).to_have_attribute("data-v17-unified","true")
                        wait(lambda:camera.get_jpeg_frame_info()[1]>0)
                        # Disable the optional neutral startup lease before
                        # taking isolation snapshots; use real STOP readback.
                        page.locator("#aiStopAll").click()
                        expect(page.locator("body")).to_have_attribute("data-pisd-v17-transition","confirmed")
                        self.assertTrue(zero(runtime))
                        expect(page.get_by_role("button",name="AI prediction only — no motor control")).to_have_attribute("data-v17-visual-epoch",str(ai.status()["manual_visual_epoch"]),timeout=10000)
                        page.locator("#aiRecordToggle").click()
                        expect(page.locator("#aiRecordingState")).to_have_attribute("data-v17-capture-state","active",timeout=15000)
                        sid=page.request.get(url+"/api/recording/status").json()["recording"]["active_session"]["session_id"]
                        before_ai=ai.status()
                        tracked=("last_raw_prediction","last_safe_command","last_corrected_command","last_motor_output","last_prediction_at_utc","last_frame_seq")
                        # age_s and active are derived from the clock; compare
                        # the complete underlying correction vector and timestamp.
                        from copy import deepcopy
                        with ai._lock:
                            before_correction=(deepcopy(ai._manual_correction),ai._manual_correction_at)
                        before_motor=motor.status()["last_command"]
                        button=page.get_by_role("button",name="AI prediction only — no motor control")
                        with page.expect_response(lambda r:r.url.endswith("/api/ai/predict-once") and r.request.method=="POST",timeout=15000) as predicted:
                            button.focus()
                            button.press("Enter")
                        data=predicted.value.json()
                        self.assertTrue(data["ok"],data)
                        self.assertTrue(data["visual_only"])
                        self.assertAlmostEqual(data["raw_prediction"]["steering"],.05,places=5)
                        self.assertAlmostEqual(data["raw_prediction"]["throttle"],.8,places=5)
                        expect(button).to_have_attribute("data-v17-manual-prediction","shown")
                        expect(button).to_have_attribute("aria-busy","false")
                        expect(button).to_have_attribute("data-v17-prediction-motion","activate")
                        icon=button.locator(".v17-prediction-icon")
                        expect(icon).to_have_count(1)
                        expect(icon.locator("circle")).to_have_count(4)
                        self.assertEqual(icon.get_attribute("stroke-width"),"3.5")
                        self.assertEqual(icon.get_attribute("viewBox"),"0 0 100 100")
                        motion_geometry=button.evaluate("""el=>{
                            const icon=el.querySelector('.v17-prediction-icon'),a=el.getBoundingClientRect(),b=icon.getBoundingClientRect();
                            return {width:a.width,height:a.height,ratio:b.width/a.width,
                                dx:Math.abs(a.x+a.width/2-b.x-b.width/2),dy:Math.abs(a.y+a.height/2-b.y-b.height/2),
                                oldGlyph:getComputedStyle(el,'::before').display,
                                activation:getComputedStyle(icon.querySelector('.v17-prediction-trace')).animationName};
                        }""")
                        self.assertGreaterEqual(motion_geometry["width"],44)
                        self.assertGreaterEqual(motion_geometry["height"],44)
                        self.assertAlmostEqual(motion_geometry["ratio"],.56,delta=.04)
                        self.assertLessEqual(motion_geometry["dx"],1)
                        self.assertLessEqual(motion_geometry["dy"],1)
                        self.assertEqual(motion_geometry["oldGlyph"],"none")
                        if not page.evaluate("matchMedia('(prefers-reduced-motion: reduce)').matches"):
                            self.assertEqual(motion_geometry["activation"],"v17-prediction-trace-in")
                        if not page.evaluate("matchMedia('(prefers-reduced-motion: reduce)').matches || matchMedia('(forced-colors: active)').matches"):
                            expect(icon.locator('.v17-prediction-signal')).to_have_css('opacity','0')
                            expect(button.locator('.v17-prediction-active-core')).to_have_css('animation-name','v17-active-secondary-core')
                            expect(button.locator('.v17-secondary-light-face')).to_have_css('animation-name','v17-active-secondary-face')
                            expect(icon.locator('.v17-prediction-terminal').first).to_have_css('animation-name','v17-active-neural-node')
                            expect(icon.locator('.v17-prediction-continuous path')).to_have_count(10)
                            expect(icon.locator('.v17-prediction-continuous .v17-trace-soft')).to_have_count(5)
                            expect(icon.locator('.v17-prediction-continuous .v17-trace-core')).to_have_count(5)
                            expect(icon.locator('.v17-prediction-halos ellipse')).to_have_count(4)
                            expect(icon.locator('.v17-prediction-continuous path').first).to_have_css('animation-name','v17-active-guide-trace')
                            expect(icon.locator('.v17-prediction-continuous path').first).to_have_css('animation-duration','2.5s')
                        guide=page.locator(".v17-manual-prediction-guide")
                        expect(guide).to_be_visible()
                        visual_light=page.locator('.v17-corridor-lighting[data-corridor-kind="visual"]')
                        expect(visual_light).to_have_attribute("data-corridor-tone","amber")
                        expect(visual_light).to_have_attribute("data-corridor-state","active")
                        expect(visual_light).to_have_attribute("data-corridor-left","ready")
                        expect(visual_light).to_have_attribute("data-corridor-right","ready")
                        expect(visual_light).to_have_attribute("data-corridor-wave","ready")
                        if not page.evaluate("matchMedia('(prefers-reduced-motion: reduce)').matches || matchMedia('(forced-colors: active)').matches"):
                            expect(visual_light).to_be_visible()
                            self.assertTrue(visual_light.evaluate("""el=>{
                                const base=el.previousElementSibling,a=base.getBoundingClientRect(),b=el.getBoundingClientRect();
                                return ['x','y','width','height'].every(k=>Math.abs(a[k]-b[k])<1)&&
                                    getComputedStyle(el.querySelector('[data-color="teal"]')).display==='none'&&
                                    getComputedStyle(el.querySelector('[data-color="amber"]')).display!=='none'&&
                                    el.querySelector('clipPath path').getAttribute('d')===base.querySelector('[data-part="surfacePath"]').getAttribute('d')&&
                                    getComputedStyle(el.querySelector('.v17-corridor-surface-pulse')).animationDuration==='4s'&&
                                    [...el.querySelectorAll('[data-color="amber"] .v17-corridor-particle:not([hidden])')].length===6&&
                                    [...el.querySelectorAll('[data-color="amber"] .v17-corridor-particle:not([hidden])')].every(p=>{
                                        const core=p.querySelector('.v17-corridor-edge-core'),a=core.getAnimations().find(a=>a.effect.getKeyframes().some(k=>k.d));
                                        return a&&a.effect.getTiming().duration===2500&&Math.abs(a.effect.getTiming().delay+2500*Number(p.dataset.pair)/3)<.01;
                                    })&&
                                    el.querySelector('[data-color="amber"] .v17-corridor-wave').getAnimations().some(a=>{
                                        const k=a.effect.getKeyframes();return k.length===25&&k[0].d!==k[12].d&&k[12].d!==k[24].d&&a.effect.getTiming().duration===5000;
                                    });
                            }"""))
                        self.assertTrue(all(guide.locator("path").evaluate_all("els=>els.map(e=>e.getAttribute('d'))")))
                        fill=guide.locator('[data-part="surfacePath"]')
                        expect(fill).to_have_count(1)
                        self.assertTrue(fill.get_attribute("d"))
                        self.assertTrue(fill.evaluate("""el=>{
                            const s=getComputedStyle(el),edge=el.parentElement.querySelector('[data-part="leftPath"]'),e=getComputedStyle(edge);
                            return el===el.parentElement.firstElementChild && el.getTotalLength()>0 &&
                                s.fill===e.stroke && s.stroke==='none' && Number(s.fillOpacity)===.18 &&
                                e.fill==='none' && e.strokeDasharray!=='none';
                        }"""))
                        self.assertEqual({k:ai.status()[k] for k in tracked},{k:before_ai[k] for k in tracked})
                        with ai._lock:
                            self.assertEqual((ai._manual_correction,ai._manual_correction_at),before_correction)
                        self.assertEqual(motor.status()["last_command"],before_motor)
                        self.assertTrue(zero(runtime));self.assertFalse(ai.status()["drive_output_enabled"])
                        samples=[data]
                        for _ in range(2):
                            with page.expect_response(lambda r:r.url.endswith("/api/ai/predict-once") and r.request.method=="POST",timeout=8000) as received:
                                page.wait_for_timeout(750)
                            sample=received.value.json()
                            self.assertTrue(sample["ok"],sample)
                            samples.append(sample)
                        seqs=[v["source_frame_seq"] for v in samples]
                        self.assertEqual(seqs,sorted(set(seqs)))
                        self.assertEqual(len(seqs),3)
                        expect(button).to_have_attribute("aria-pressed","true")
                        # Subsequent genuine samples must not replay activation.
                        self.assertFalse(icon.locator(".v17-prediction-trace").evaluate("el=>el.getAnimations().some(a=>a.playState==='running')"))
                        expect(button).to_have_attribute("aria-busy","false")
                        self.assertEqual({k:ai.status()[k] for k in tracked},{k:before_ai[k] for k in tracked})
                        with ai._lock:
                            self.assertEqual((ai._manual_correction,ai._manual_correction_at),before_correction)
                        self.assertEqual(motor.status()["last_command"],before_motor)
                        self.assertTrue(zero(runtime))
                        reverse_sample_pending={"value":True}
                        reverse_toggle_check={}
                        def inject_reverse_visual_sample(route):
                            response=route.fetch()
                            if reverse_sample_pending["value"]:
                                payload=response.json()
                                payload["raw_prediction"]={**payload["raw_prediction"],"throttle":-.8}
                                reverse_sample_pending["value"]=False
                                route.fulfill(response=response,json=payload,headers={**response.headers,"x-pisd-test-reverse":"1"})
                            else:
                                route.fulfill(response=response)
                        try:
                            # An already-in-flight genuine forward response
                            # can arrive after route installation. Match the
                            # injected response itself, never the next arbitrary
                            # prediction response. All reversal checks remain.
                            with page.expect_response(lambda r:r.url.endswith("/api/ai/predict-once") and r.request.method=="POST" and r.headers.get("x-pisd-test-reverse")=="1",timeout=8000) as reverse_response:
                                page.route("**/api/ai/predict-once",inject_reverse_visual_sample)
                                page.wait_for_timeout(100)
                            reverse=reverse_response.value.json()
                            self.assertAlmostEqual(reverse["raw_prediction"]["throttle"],-.8,places=5)
                            expect(guide).to_be_hidden()
                            expect(visual_light).to_be_hidden()
                            # The former independent raw-visibility switch
                            # was replaced by the prediction activation icon.
                            # The actual-command switch must not reveal a
                            # reverse prediction or disable inference.
                            guide_toggle=page.locator("#aiOverlayToggle")
                            initial=guide_toggle.get_attribute("aria-pressed")
                            guide_toggle.click()
                            expect(guide_toggle).to_have_attribute("aria-pressed","false" if initial=="true" else "true")
                            expect(guide).to_be_hidden()
                            guide_toggle.click()
                            expect(guide_toggle).to_have_attribute("aria-pressed",initial)
                            expect(guide).to_be_hidden()
                            expect(button).to_have_attribute("aria-pressed","true")
                            with page.expect_response(lambda r:r.url.endswith("/api/ai/predict-once") and r.request.method=="POST",timeout=8000) as forward_response:
                                page.wait_for_timeout(100)
                            forward=forward_response.value.json()
                            self.assertGreater(forward["source_frame_seq"],reverse["source_frame_seq"])
                            expect(guide).to_be_visible()
                            reverse_toggle_check={"reverse_source_frame_seq":reverse["source_frame_seq"],
                                "forward_source_frame_seq":forward["source_frame_seq"],"hidden_after_toggle_off_on":True,
                                "visible_after_fresh_forward_sample":True}
                        finally:
                            page.unroute("**/api/ai/predict-once",inject_reverse_visual_sample)
                        page.locator("#aiOverlayToggle").click()
                        expect(page.locator("#aiOverlayToggle")).to_have_attribute("aria-pressed","false")
                        expect(guide).to_be_visible()
                        expect(visual_light).to_have_attribute("data-corridor-tone","amber")
                        page.locator("#aiOverlayToggle").click()
                        shot(page,"v17-m07-manual-prediction")
                        button.focus()
                        button.press("Space")
                        expect(button).to_have_attribute("aria-pressed","false")
                        expect(guide).to_be_hidden()
                        expect(visual_light).to_be_hidden()
                        idle_requests=[]
                        def observe(req):
                            if req.method=="POST" and req.url.endswith("/api/ai/predict-once"):idle_requests.append(req.url)
                        page.on("request",observe)
                        page.wait_for_timeout(1800)
                        self.assertEqual(idle_requests,[])
                        # Exercise actual browser STOP while a continuous preview
                        # is enabled, not merely the independent HTTP STOP test.
                        with page.expect_response(lambda r:r.url.endswith("/api/ai/predict-once") and r.request.method=="POST",timeout=8000):
                            button.click()
                        expect(guide).to_be_visible()
                        retained_stop=assert_retained_visual_stop(page,runtime,ai,button,guide)
                        # The explicit off action, not a confirmed red STOP,
                        # disables the independent preview and all future samples.
                        button.click()
                        expect(button).to_have_attribute("aria-pressed","false")
                        expect(guide).to_be_hidden()
                        self.assertTrue(zero(runtime))
                        idle_requests.clear()
                        page.wait_for_timeout(1800)
                        self.assertEqual(idle_requests,[])
                        expect(guide).to_be_hidden()
                        page.remove_listener("request",observe)
                        page.locator("#aiRecordToggle").click()
                        expect(page.locator("#aiRecordingState")).to_have_attribute("data-v17-capture-state","off",timeout=15000)
                        items=page.request.get(url+"/api/recording/items").json()["collections"]["recordings"]
                        item=next(v for v in items if v["id"].endswith(sid))
                        archive=page.request.get(url+"/api/recording/download.zip",params={"kind":"recording","id":item["id"]})
                        self.assertTrue(archive.ok)
                        contents=archive.body()
                        dest=evidence/"v17-m07-manual-prediction-recording.zip";dest.write_bytes(contents)
                        with zipfile.ZipFile(io.BytesIO(contents)) as z:
                            self.assertIsNone(z.testzip())
                            rn=next(n for n in z.namelist() if n.endswith("/records.jsonl"));prefix=rn.rsplit("/",1)[0]
                            records=[json.loads(v) for v in z.read(rn).splitlines()]
                            labels=[json.loads(v) for v in z.read(prefix+"/labels.jsonl").splitlines()]
                            manifest=json.loads(z.read(prefix+"/manifest.json"))
                            self.assertTrue(records)
                            self.assertEqual(len(records),len(labels));self.assertEqual(len(labels),manifest["frame_count"]);self.assertFalse(manifest["running"])
                            for row,label in zip(records,labels):
                                cmd=row["motor_state"]["last_command"]
                                self.assertEqual(label["control_label_source"],"manual_command")
                                self.assertEqual((label["steering"],label["throttle"]),(cmd.get("steering",0),cmd.get("throttle",0)))
                                self.assertEqual((label["steering"],label["throttle"]),(0,0))
                                self.assertEqual(label["overlay_settings"]["physical_overlay"],saved_physical)
                                self.assertEqual(row["overlay_settings"]["physical_overlay"],saved_physical)
                                with Image.open(io.BytesIO(z.read(prefix+"/"+label["frame"]))) as im:im.verify()
                        (evidence/"v17-m07-manual-prediction.json").write_text(json.dumps({"revision":os.environ.get("GITHUB_SHA"),"hardware_enabled":False,"raw":data["raw_prediction"],"source_frame_sequences":seqs,"reverse_toggle_check":reverse_toggle_check,"isolated_ai_history":True,"unchanged_motor_command":True,"neutral":zero(runtime),"independent_actual_toggle":True,"off_requests":len(idle_requests),"browser_stop_cancelled_stale_sample":True,"stop_option_a":retained_stop,"recording_frames":len(labels),"recording_sha256":digest(dest),"screenshot_sha256":screenshots["v17-m07-manual-prediction"]},indent=2))
                        # Deliberately block one visual inference, then exercise
                        # real HTTP handlers on independent Flask clients.
                        import threading
                        from concurrent.futures import ThreadPoolExecutor
                        entered,release=threading.Event(),threading.Event()
                        real_predict=ai._predict_snapshot
                        def held(frame,snapshot):
                            entered.set()
                            if not release.wait(5):raise RuntimeError("test release timeout")
                            return real_predict(frame,snapshot)
                        def visual():
                            with runtime._app.test_client() as c:
                                r=c.post("/api/ai/predict-once",json={},headers={"X-PiSD-Manual-Visual-Prediction":"1"})
                                return r.status_code,r.get_json()
                        def post(path,payload):
                            with runtime._app.test_client() as c:
                                r=c.post(path,json=payload)
                                return r.status_code,r.get_json()
                        with ThreadPoolExecutor(max_workers=3) as pool,patch.object(ai,"_predict_snapshot",side_effect=held):
                            future=pool.submit(visual)
                            try:
                                self.assertTrue(entered.wait(5))
                                busy=pool.submit(visual).result(timeout=2)
                                self.assertEqual(busy[0],409)
                                self.assertIn("busy",busy[1]["message"].lower())
                                start=pool.submit(post,"/api/ai/start",{"mode":"preview"}).result(timeout=2)
                                self.assertEqual(start[0],409)
                                self.assertIn("busy",start[1]["message"].lower())
                                stopped=pool.submit(post,"/api/control/stop",{}).result(timeout=2)
                                self.assertEqual(stopped[0],200,stopped[1])
                                self.assertFalse(future.done())
                                self.assertTrue(zero(runtime))
                            finally:
                                release.set()
                            discarded=future.result(timeout=10)
                            self.assertEqual(discarded[0],409,discarded)
                        self.assertFalse(ai.status()["running"])
                        self.assertTrue(zero(runtime))
                        (evidence/"v17-m07-visual-concurrency.json").write_text(json.dumps({"revision":os.environ.get("GITHUB_SHA"),"hardware_enabled":False,"second_prediction_status":busy[0],"ai_start_status":start[0],"stop_before_inference_release_status":stopped[0],"late_visual_status":discarded[0],"neutral":zero(runtime)},indent=2))
                        # Verify each historical route alias uses the same
                        # isolated physical engine and visual-only control.
                        # No hidden legacy preview worker or mode navigation.
                        physical_cases=[]
                        for mode in ("manual","ai"):
                            page.goto(url+"/drive?mode="+mode+"&overlay=physical_v1",wait_until="domcontentloaded")
                            expect(page.locator("body")).to_have_attribute("data-v17-physical-candidate","true")
                            expect(page.locator("body")).to_have_attribute("data-v17-unified","true")
                            expect(page.locator("body")).to_have_attribute("data-pisd-v17","ai")
                            self.assertTrue(page.evaluate("typeof PiSDPhysicalGeometry==='object' && typeof PiSDOverlayGeometry==='undefined'"))
                            expect(page.locator("#aiLive")).to_have_count(0)
                            expect(page.locator("#aiPreviewFrame")).to_have_attribute("data-preview-mode","live",timeout=15000)
                            page.wait_for_function("""()=>{const i=document.querySelector('#aiPreviewFrame img');return i.naturalWidth>0&&new URL(i.currentSrc||i.src,location.href).pathname==='/video_feed'}""",timeout=15000)
                            page.locator("#aiStopAll").click()
                            expect(page.locator("body")).to_have_attribute("data-pisd-v17-transition","confirmed")
                            button=page.get_by_role("button",name="AI prediction only — no motor control")
                            expect(button).to_have_attribute("data-v17-visual-epoch",str(ai.status()["manual_visual_epoch"]),timeout=10000)
                            with page.expect_response(lambda r:r.url.endswith("/api/ai/predict-once") and r.request.method=="POST",timeout=15000) as physical_prediction:
                                button.click()
                            prediction=physical_prediction.value.json()
                            self.assertTrue(prediction["ok"] and prediction["visual_only"],prediction)
                            expect(button).to_have_attribute("data-v17-manual-prediction","shown")
                            guide=page.locator(".v17-manual-prediction-guide")
                            expect(guide).to_be_visible(timeout=10000)
                            self.assertTrue(guide.locator('[data-part="centerPath"]').get_attribute("d"))
                            fill=guide.locator('[data-part="surfacePath"]')
                            expect(fill).to_have_count(1)
                            self.assertTrue(fill.get_attribute("d"))
                            self.assertTrue(fill.evaluate("""el=>{
                                const s=getComputedStyle(el),edge=el.parentElement.querySelector('[data-part="leftPath"]'),e=getComputedStyle(edge);
                                return el===el.parentElement.firstElementChild && el.getTotalLength()>0 &&
                                    s.fill===e.stroke && s.stroke==='none' && Number(s.fillOpacity)===.18 &&
                                    e.fill==='none' && e.strokeDasharray!=='none';
                            }"""))
                            self.assertTrue(zero(runtime))
                            self.assertFalse(ai.status()["running"])
                            self.assertFalse(ai.status()["drive_output_enabled"])
                            command=page.locator("#aiOverlayToggle")
                            initial=command.get_attribute("aria-pressed")
                            command.click()
                            expect(command).to_have_attribute("aria-pressed","false" if initial=="true" else "true")
                            expect(guide).to_be_visible()
                            command.click()
                            expect(command).to_have_attribute("aria-pressed",initial)
                            expect(guide).to_be_visible()
                            button.click()
                            expect(button).to_have_attribute("aria-pressed","false")
                            expect(button).to_have_attribute("data-v17-prediction-motion","deactivate")
                            expect(button).to_have_attribute("aria-busy","false")
                            expect(guide).to_be_hidden()
                            with page.expect_response(lambda r:r.url.endswith("/api/ai/predict-once") and r.request.method=="POST",timeout=15000):
                                button.click()
                            expect(guide).to_be_visible()
                            stop_evidence=assert_retained_visual_stop(page,runtime,ai,button,guide)
                            button.click()
                            expect(guide).to_be_hidden()
                            expect(button).to_have_attribute("aria-pressed","false")
                            expect(button).to_have_attribute("data-v17-prediction-motion","deactivate")
                            expect(button).to_have_attribute("aria-busy","false")
                            self.assertTrue(guide.locator("path").evaluate_all("els=>els.every(e=>!e.getAttribute('d'))"))
                            expect(page.locator("#aiOverlayPathSvg")).to_have_attribute("visibility","hidden")
                            self.assertFalse(ai.status()["running"])
                            self.assertTrue(zero(runtime))
                            # Confirm neutral physical reference rather than
                            # expecting retired candidate-specific status text.
                            expect(page.locator("#aiPreviewFrame")).to_have_attribute("data-overlay-motion","stopped",timeout=15000)
                            physical_cases.append({"alias":mode,"visual_only":True,"independent_actual_toggle":True,"stop":True,"neutral":True,"stop_option_a":stop_evidence})
                        p=evidence/"v17-physical-driving-candidate.png";page.screenshot(path=str(p),full_page=True)
                        (evidence/"v17-physical-driving-candidate.json").write_text(json.dumps({"revision":os.environ.get("GITHUB_SHA"),"hardware_enabled":False,"manual_raw":True,"ai_raw":True,"legacy_engine_loaded":False,"stop":True,"neutral":zero(runtime),"cases":physical_cases,"screenshot":p.name,"sha256":digest(p)},indent=2))
                        # BR02: exercise the actual guarded Settings/Back journey
                        # with unchanged and changed model, never restoring drive.
                        button.click()
                        expect(button).to_have_attribute("data-v17-manual-prediction","shown",timeout=15000)
                        original_model=ai.status()["model_id"]
                        page.get_by_role("link",name="Settings",exact=True).click()
                        expect(page.locator("#v17SettingsStatus")).to_contain_text("Saved settings loaded",timeout=15000)
                        page.get_by_role("link",name="Back to drive").click()
                        button=page.get_by_role("button",name="AI prediction only — no motor control")
                        expect(button).to_have_attribute("data-v17-manual-prediction","shown",timeout=15000)
                        self.assertEqual(ai.status()["model_id"],original_model)
                        self.assertTrue(zero(runtime))
                        self.assertFalse(ai.status()["running"])
                        self.assertFalse(ai.status()["drive_output_enabled"])
                        page.get_by_role("link",name="Settings",exact=True).click()
                        expect(page.locator("#v17SettingsStatus")).to_contain_text("Saved settings loaded",timeout=15000)
                        # M04: real generated Keras model via the new workspace.
                        page.locator("#v17Models").click()
                        expect(page.locator("#v17ModelSelect option[value='browser_fixture.keras']")).to_have_count(1,timeout=15000)
                        copy=Path(temp)/"m04_copy.keras";copy.write_bytes(fixture.read_bytes())
                        page.locator("#v17ModelFile").set_input_files(str(copy))
                        page.locator("#v17UploadModel").click()
                        expect(page.locator("#v17ModelSelect option[value='m04_copy.keras']")).to_have_count(1,timeout=30000)
                        expect(page.locator("#v17LoadModel")).to_be_enabled(timeout=30000)
                        page.locator("#v17ModelSelect").select_option("m04_copy.keras")
                        page.locator("#v17LoadModel").click()
                        wait(lambda:ai.status()["model_ready"] and ai.status()["model_id"]=="m04_copy.keras")
                        # Prediction was intentionally moved from model
                        # Settings to the cockpit. Test the newly uploaded
                        # model through its actual supported journey.
                        expect(page.locator("#v17LoadModel")).to_be_enabled(timeout=30000)
                        unexpected=[]
                        def observe_return(request):
                            if request.method=="POST" and request.url.endswith(("/api/ai/predict-once","/api/ai/start","/api/control/manual")):
                                unexpected.append(request.url)
                        page.on("request",observe_return)
                        try:
                            page.get_by_role("link",name="Back to drive").click()
                            expect(page.locator("body")).to_have_attribute("data-v17-unified","true")
                            expect(page.locator("#aiPreviewFrame")).to_have_attribute("data-preview-mode","live",timeout=15000)
                            page.locator("#aiStopAll").click()
                            expect(page.locator("body")).to_have_attribute("data-pisd-v17-transition","confirmed")
                            button=page.get_by_role("button",name="AI prediction only — no motor control")
                            expect(button).to_have_attribute("data-v17-visual-epoch",str(ai.status()["manual_visual_epoch"]),timeout=10000)
                            expect(button).to_have_attribute("aria-pressed","false")
                            expect(page.locator(".v17-manual-prediction-guide")).to_be_hidden()
                            page.wait_for_timeout(1800)
                            self.assertEqual(unexpected,[])
                            self.assertTrue(zero(runtime))
                            self.assertFalse(ai.status()["running"])
                            self.assertFalse(ai.status()["drive_output_enabled"])
                        finally:
                            page.remove_listener("request",observe_return)
                        expect(button).to_be_enabled()
                        with page.expect_response(lambda r:r.url.endswith("/api/ai/predict-once") and r.request.method=="POST",timeout=30000) as predicted:
                            button.click()
                        sample=predicted.value.json()
                        self.assertTrue(sample["ok"] and sample["visual_only"],sample)
                        self.assertEqual(sample["model_id"],"m04_copy.keras")
                        expect(button).to_have_attribute("aria-pressed","true")
                        self.assertTrue(zero(runtime))
                        self.assertFalse(ai.status()["running"])
                        self.assertFalse(ai.status()["drive_output_enabled"])
                        button.click()
                        expect(button).to_have_attribute("aria-pressed","false")
                        expect(page.locator(".v17-manual-prediction-guide")).to_be_hidden()
                        page.get_by_role("link",name="Settings",exact=True).click()
                        expect(page.locator("#v17SettingsStatus")).to_contain_text("Saved settings loaded",timeout=15000)
                        page.locator("#v17Models").click()
                        expect(page.locator("#v17ModelSelect option[value='m04_copy.keras']")).to_have_count(1,timeout=15000)
                        page.locator("#v17ModelSelect").select_option("m04_copy.keras")
                        expect(page.locator("#v17DeleteModel")).to_be_enabled()
                        confirm=page.get_by_role("group",name="Confirm destructive action")
                        page.locator("#v17DeleteModel").click()
                        expect(confirm).to_contain_text("m04_copy.keras")
                        confirm.get_by_role("button",name="Cancel").click()
                        self.assertTrue((workspace/"models"/"m04_copy.keras").exists())
                        page.locator("#v17DeleteModel").click()
                        with page.expect_response(lambda r:r.url.endswith("/api/ai/delete-model") and r.request.method=="POST") as deleted:
                            confirm.get_by_role("button",name="Delete permanently").click()
                        self.assertTrue(deleted.value.json()["ok"])
                        expect(page.locator("#v17ModelSelect option[value='m04_copy.keras']")).to_have_count(0)
                        self.assertTrue(fixture.exists())
                        self.assertTrue(zero(runtime))
                        p=evidence/"v17-m04-model-workflow.png";page.screenshot(path=str(p),full_page=True)
                        (evidence/"v17-m04-model-workflow.json").write_text(json.dumps({"revision":os.environ.get("GITHUB_SHA"),
                            "hardware_enabled":False,"upload_load_predict_cancel_delete":True,"original_model_retained":True,
                            "settings_same_model_retained":True,"settings_changed_model_requires_explicit_enable":True,"unexpected_return_requests":len(unexpected),
                            "screenshot":p.name,"sha256":digest(p)},indent=2))
                        self.assertFalse(page_errors,page_errors)
                    finally:
                        browser.close()
            finally:
                runtime.close()

if __name__ == "__main__":
    unittest.main(verbosity=2)
