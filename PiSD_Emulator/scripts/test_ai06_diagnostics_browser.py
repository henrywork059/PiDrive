"""Full-duration real PiSD diagnostic browser workload, virtual camera only."""
import hashlib
import json
import os
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from test_scenarios import ROOT, PiSDRuntime, free_port, zero
from pisd.app import create_app
from pisd.core.model_manifest import make_manifest, write_manifest
from playwright.sync_api import sync_playwright, expect
from werkzeug.serving import make_server


class AI06BrowserTests(unittest.TestCase):
    def test_full_workload_cancel_and_restart(self):
        import tensorflow as tf
        evidence = Path(os.environ.get("PISD_EMULATOR_EVIDENCE", "emulator-scenario-evidence")).resolve()
        evidence.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory() as temp, patch.dict(os.environ, {"PISD_ACCESS_TOKEN": "", "PISD_OPERATOR_PIN": ""}):
            root = Path(temp)
            (root / "config").mkdir()
            (root / "models").mkdir()
            config = root / "config" / "runtime_settings.json"
            config.write_text(json.dumps({"camera": {"fps": 15, "live_preview_fps": 10},
                                          "ai_mode": {"model_id": "diagnostic.tflite", "update_hz": 5},
                                          "manual_drive": {"recording_fps": 4}}), encoding="utf-8")
            class Fixture(tf.Module):
                @tf.function(input_signature=[tf.TensorSpec([1,32,32,3], tf.float32)])
                def infer(self, image):
                    mean = tf.reduce_mean(image, axis=[1,2,3])*0.0
                    return tf.stack([mean+.05, mean+.3], axis=1)
            fixture = Fixture()
            model = root / "models" / "diagnostic.tflite"
            model.write_bytes(tf.lite.TFLiteConverter.from_concrete_functions(
                [fixture.infer.get_concrete_function()], fixture).convert())
            write_manifest(model, make_manifest(model, model_kind="steering_control", width=32, height=32))
            original_config = config.read_bytes()
            original_model = hashlib.sha256(model.read_bytes()).hexdigest()
            port, control_port = free_port(), free_port()
            while port == control_port:
                control_port = free_port()
            runtime = PiSDRuntime(ROOT, workspace=root, port=port, control_port=control_port)
            app = create_app(diagnostics_only=True, runtime_root=root, emulator=runtime)
            benchmark = app.config["pisd_ai06_benchmark"]
            server = make_server("127.0.0.1", port, app, threaded=True)
            server_thread = threading.Thread(target=server.serve_forever, daemon=True)
            server_thread.start()
            runtime.engine.start()
            url = f"http://127.0.0.1:{port}"
            errors = []
            try:
                with sync_playwright() as p:
                    browser = p.chromium.launch()
                    page = browser.new_page(viewport={"width": 1280,"height":800})
                    page.on("pageerror", lambda e: errors.append(str(e)))
                    page.goto(url+"/settings", wait_until="domcontentloaded")
                    expect(page.locator("#ai06Start")).to_be_disabled()
                    page.locator("#ai06Ack").check()
                    expect(page.locator("#ai06Start")).to_be_enabled(timeout=15000)
                    page.locator("#ai06Start").click()
                    expect(page.locator("#ai06Cancel")).to_be_enabled(timeout=15000)
                    expect(page.locator("#ai06Status")).to_contain_text("Camera, live preview, inference and recording active.",timeout=30000)
                    self.assertTrue(zero(runtime))
                    self.assertEqual(page.request.post(url+"/api/control/manual", data={"throttle":1}).status,404)
                    self.assertEqual(page.request.post(url+"/api/ai/start", data={"mode":"drive"}).status,404)
                    page.screenshot(path=str(evidence/"ai06-measuring.png"),full_page=True)
                    page.locator("#ai06Cancel").click()
                    expect(page.locator("#ai06Export")).to_be_visible(timeout=30000)
                    cancelled = page.request.get(url+"/api/diagnostics/ai06/report").json()
                    self.assertEqual(cancelled["status"],"cancelled",cancelled)
                    self.assertFalse(cancelled["qualification_granted"])
                    page.locator("#ai06Ack").check()
                    page.locator("#ai06Start").click()
                    expect(page.locator("#ai06Status")).to_contain_text("Camera, live preview, inference and recording active.",timeout=30000)
                    # No shortened duration, mocked clock or substituted camera.
                    expect(page.locator("#ai06Export")).to_be_visible(timeout=220000)
                    final = page.request.get(url+"/api/diagnostics/ai06/report").json()
                    (evidence/"ai06-full-workload.json").write_text(json.dumps(final,indent=2),encoding="utf-8")
                    self.assertEqual(final["status"],"measurement_complete_not_qualification",final.get("error"))
                    self.assertGreaterEqual(final["elapsed_seconds"],180)
                    self.assertGreater(final["recorded_frames"],0)
                    self.assertGreater(final["inference_latency"]["count"],0)
                    self.assertGreater(final["preview_frames_sent"],0)
                    self.assertGreater(final["camera_fps"],0)
                    self.assertEqual(final["camera_backend"],"emulator")
                    self.assertFalse(final["qualification_granted"])
                    self.assertFalse(final["motor_hardware_enabled"])
                    self.assertTrue(zero(runtime))
                    expect(page.locator("#ai06Results")).to_be_visible()
                    page.screenshot(path=str(evidence/"ai06-complete.png"),full_page=True)
                    page.set_viewport_size({"width":390,"height":844})
                    page.screenshot(path=str(evidence/"ai06-complete-mobile.png"),full_page=True)
                    self.assertFalse(errors,errors)
                    browser.close()
                self.assertEqual(config.read_bytes(),original_config)
                self.assertEqual(hashlib.sha256(model.read_bytes()).hexdigest(),original_model)
                self.assertEqual(list(root.glob(".pisd-ai06-*")),[])
                self.assertFalse((root/"recordings").exists())
            finally:
                benchmark.cancelled.set()
                if benchmark.worker:
                    benchmark.worker.join(15)
                server.shutdown()
                server.server_close()
                server_thread.join(5)
                runtime.engine.stop()


if __name__ == "__main__":
    unittest.main(verbosity=2)
