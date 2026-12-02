"""AI06 diagnostic route and measurement contracts; hardware never constructed."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from pisd.app import create_app
from pisd.core.ai06_diagnostics import fingerprint, latency_summary, DURATION_SECONDS


class DiagnosticTests(unittest.TestCase):
    def setUp(self):
        self.workspace = tempfile.TemporaryDirectory()
        self.addCleanup(self.workspace.cleanup)
        self.env = patch.dict(os.environ, {"PISD_ACCESS_TOKEN": "", "PISD_OPERATOR_PIN": ""})
        self.env.start()
        self.addCleanup(self.env.stop)

    def test_exclusive_routes_and_no_services_before_start(self):
        with patch("pisd.core.ai06_diagnostics.MotorService") as motor, patch("pisd.app.MotorService") as normal:
            app = create_app(runtime_root=self.workspace.name, diagnostics_only=True)
            client = app.test_client()
            self.assertEqual(client.get("/settings").status_code, 200)
            self.assertIn(b"Driving unavailable", client.get("/settings").data)
            state = client.get("/api/diagnostics/ai06/status").get_json()
            self.assertFalse(state["motor_hardware_enabled"])
            self.assertFalse(state["driving_available"])
            self.assertEqual(state["duration_seconds"], 180)
            for route in ("/api/control/manual", "/api/ai/start", "/api/v17/authority/claim",
                          "/api/motor/tune-run", "/api/ai/manual-throttle", "/api/settings/apply"):
                self.assertEqual(client.post(route, json={}).status_code, 404, route)
            for value in (False, "true", 1, None):
                self.assertEqual(client.post("/api/diagnostics/ai06/start",
                    json={"stationary_motor_power_isolated": value}).status_code, 400)
            self.assertEqual(client.get("/api/diagnostics/ai06/report").status_code, 409)
            self.assertEqual(client.post("/api/diagnostics/ai06/cancel",json={"run_id":"stale"}).status_code,409)
            motor.assert_not_called()
            normal.assert_not_called()

    def test_conflicting_launcher_modes_refused(self):
        for kwargs in ({"hardware_enabled": True, "diagnostics_only": True},
                       {"diagnostics_physical_camera": True},
                       {"diagnostics_only": True, "qualify_ai_watchdog": True},
                       {"diagnostics_only": True, "emulator_frame_port": 8760}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                create_app(runtime_root=self.workspace.name, **kwargs)

    def test_missing_config_report_is_failure_not_qualification(self):
        app = create_app(runtime_root=self.workspace.name, diagnostics_only=True)
        client = app.test_client()
        response = client.post("/api/diagnostics/ai06/start", json={"stationary_motor_power_isolated": True})
        self.assertEqual(response.status_code, 202)
        benchmark = app.config["pisd_ai06_benchmark"]
        benchmark.worker.join(5)
        self.assertFalse(benchmark.worker.is_alive())
        state = client.get("/api/diagnostics/ai06/status").get_json()
        self.assertEqual(state["state"], "failed")
        self.assertFalse(state["qualification_granted"])
        report = client.get("/api/diagnostics/ai06/report").get_json()
        self.assertFalse(report["qualification_granted"])
        self.assertIn("error", report)
        self.assertEqual(list(Path(self.workspace.name).glob(".pisd-ai06-*")), [])

    def test_fingerprint_and_latency(self):
        a = fingerprint({"camera":{"fps":30}}, "m", "s", {"a":"b"}, "tflite")
        b = fingerprint({"camera":{"fps":29}}, "m", "s", {"a":"b"}, "tflite")
        self.assertNotEqual(a,b)
        self.assertNotEqual(a,fingerprint({"camera":{"fps":30}}, "changed", "s", {"a":"b"}, "tflite"))
        self.assertEqual(a,fingerprint({"camera":{"fps":30}}, "m", "s", {"a":"b"}, "tflite"))
        self.assertEqual(latency_summary([1,2,3,4])["p95_ms"],4)
        self.assertEqual(latency_summary([1,2,3,4])["median_ms"],2.5)
        self.assertIsNone(latency_summary([]))
        with self.assertRaises(ValueError):
            latency_summary([float("nan")])
        self.assertEqual(DURATION_SECONDS,180)

if __name__ == "__main__":
    unittest.main()
