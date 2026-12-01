"""CI1-A: strict affirmative authorization, isolated simulation only."""
import tempfile
import unittest
from unittest.mock import patch

from pisd.app import create_app
from pisd.core.errors import PiSDErrorCodes


MISSING = object()
INVALID = (False, None, 0, 1, -1, 1.0, "", "false", "true", [], [True], {}, {"yes": True}, MISSING)


def payload(base, key, value):
    result = dict(base)
    if value is MISSING:
        result.pop(key, None)
    else:
        result[key] = value
    return result


class CoreAuthorizationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.app = create_app(hardware_enabled=False, runtime_root=self.tmp.name)
        self.services = self.app.config["pisd_services"]
        self.motor = self.services["motor"]
        self.ai = self.services["ai_drive"]
        self.fence = self.app.config["pisd_authority_fence"]
        self.client = self.app.test_client()
        self.assertFalse(self.motor.left.hardware_enabled)
        self.assertFalse(self.motor.right.hardware_enabled)

    def tearDown(self):
        self.client.post("/api/control/stop", json={})
        self.ai.close()
        self.motor.close()
        self.services["camera"].stop()
        self.tmp.cleanup()

    def test_legacy_hardware_acknowledgements(self):
        cases = (
            ("/api/control/manual", {"throttle": .2}, "update_manual", ("safety_ack", "enable_motor_output")),
            ("/api/motor/tune-run", {"throttle": .2, "duration": .05}, "run_timed_drive", ("safety_ack", "enable_motor_output")),
            ("/api/motor/test-channel", {"side": "left", "speed": .2}, "test_motor_channel", ("enable_motor_output",)),
        )
        for route, base, method, keys in cases:
            for key in keys:
                for value in INVALID:
                    with self.subTest(route=route, key=key, value=value):
                        data = payload(dict(base, safety_ack=True, enable_motor_output=True), key, value)
                        # Change only the service's authorization flag. Actual
                        # drivers were constructed with hardware disabled.
                        with patch.object(self.motor, "hardware_enabled", True), \
                             patch.object(self.motor, method) as write, \
                             patch.object(self.ai, "stop", wraps=self.ai.stop) as ai_stop, \
                             patch.object(self.ai, "keep_preview_for_manual_override", wraps=self.ai.keep_preview_for_manual_override) as override:
                            epoch = self.fence.epoch
                            response = self.client.post(route, json=data)
                            self.assertEqual(response.status_code, 403, response.get_json())
                            self.assertEqual(response.get_json()["code"], PiSDErrorCodes.MOTOR_TEST_UNARMED)
                            self.assertFalse(response.get_json()["ok"])
                            write.assert_not_called()
                            ai_stop.assert_not_called()
                            override.assert_not_called()
                            self.assertEqual(self.fence.epoch, epoch)
                        self.assertFalse(self.motor.status()["manual_lease_active"])

    def test_valid_legacy_and_neutral_recovery(self):
        with patch.object(self.motor, "hardware_enabled", True):
            response = self.client.post("/api/control/manual", json={
                "throttle": .2, "safety_ack": True, "enable_motor_output": True})
            self.assertEqual(response.status_code, 200, response.get_json())
            self.assertGreater(self.motor.last_left, 0)
            # Existing neutral path remains available without arming.
            response = self.client.post("/api/control/manual", json={"throttle": 0})
            self.assertEqual(response.status_code, 200, response.get_json())
            self.assertEqual(self.motor.last_left, 0)
            self.assertEqual(self.client.post("/api/control/stop", json={}).status_code, 200)
            with patch.object(self.motor, "test_motor_channel", return_value={"ok": True}) as channel:
                response = self.client.post("/api/motor/test-channel", json={"side": "left", "enable_motor_output": True})
                self.assertEqual(response.status_code, 200, response.get_json())
                channel.assert_called_once()
            with patch.object(self.motor, "run_timed_drive", return_value={"ok": True}) as tune:
                response = self.client.post("/api/motor/tune-run", json={"throttle": .2, "safety_ack": True, "enable_motor_output": True})
                self.assertEqual(response.status_code, 200, response.get_json())
                tune.assert_called_once()

    def test_ai_api_and_direct_service_reject_before_model_preparation(self):
        for hardware, key in ((False, "safety_ack"), (True, "safety_ack"), (True, "enable_motor_output")):
            for value in INVALID:
                with self.subTest(hardware=hardware, key=key, value=value):
                    data = payload({"mode": "drive", "safety_ack": True, "enable_motor_output": True}, key, value)
                    with patch.object(self.motor, "hardware_enabled", hardware), \
                         patch.object(self.ai, "_ensure_model_ready_for_run") as prepare, \
                         patch.object(self.motor, "update") as write:
                        response = self.client.post("/api/ai/start", json=data)
                        self.assertEqual(response.status_code, 409, response.get_json())
                        self.assertEqual(response.get_json()["code"], PiSDErrorCodes.AI_UNARMED)
                        direct = self.ai.start(self.services["camera"], self.motor, **data)
                        self.assertFalse(direct["ok"])
                        self.assertEqual(direct["code"], PiSDErrorCodes.AI_UNARMED)
                        prepare.assert_not_called()
                        write.assert_not_called()
                        self.assertFalse(self.ai.status()["running"])
        # Valid preview and simulation drive still reach existing model admission.
        sentinel = {"ok": False, "message": "test model preparation sentinel"}
        with patch.object(self.ai, "_ensure_model_ready_for_run", return_value=sentinel) as prepare:
            self.assertEqual(self.ai.start(self.services["camera"], self.motor, mode="preview"), sentinel)
            self.assertEqual(self.ai.start(self.services["camera"], self.motor, mode="drive", safety_ack=True), sentinel)
            self.assertEqual(prepare.call_count, 2)

    def test_malformed_legacy_json_does_not_revoke_admission(self):
        for body in ("{", "null", "[]", "true"):
            with self.subTest(body=body):
                epoch = self.fence.epoch
                with patch.object(self.motor, "update_manual") as write:
                    response = self.client.post("/api/control/manual", data=body, content_type="application/json")
                    self.assertEqual(response.status_code, 400)
                    write.assert_not_called()
                    self.assertEqual(self.fence.epoch, epoch)

    def test_v17_claim_and_motion_keep_strict_policy(self):
        for key in ("safety_ack", "enable_motor_output"):
            for value in INVALID:
                with self.subTest(key=key, value=value):
                    data = payload({"safety_ack": True, "enable_motor_output": True}, key, value)
                    response = self.client.post("/api/v17/authority/claim", json=data)
                    self.assertEqual(response.status_code, 403)
                    self.assertIsNone(self.fence.token)
        claim = self.client.post("/api/v17/authority/claim", json={"safety_ack": True, "enable_motor_output": True})
        self.assertEqual(claim.status_code, 200)
        token = claim.get_json()["authority_token"]
        epoch = self.fence.epoch
        deadline = self.fence.deadline
        with patch.object(self.motor, "update_manual") as write:
            response = self.client.post("/api/control/manual", json={"throttle": .2, "safety_ack": "false", "enable_motor_output": True},
                                        headers={"X-PiSD-V17": "1", "X-PiSD-Authority": token, "X-PiSD-Sequence": "1"})
            self.assertEqual(response.status_code, 403)
            write.assert_not_called()
        self.assertEqual(self.fence.epoch, epoch)
        self.assertEqual(self.fence.deadline, deadline)
        self.assertEqual(self.fence.token, token)
        self.assertEqual(self.client.post("/api/control/stop", json={}).status_code, 200)


if __name__ == "__main__":
    unittest.main()
