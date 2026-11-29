"""C02 provisional fault containment: fake adapters and hardware-disabled HTTP."""
import tempfile
import unittest
from unittest.mock import Mock, patch

from pisd.app import create_app
from pisd.services.motor_service import MotorService


class Adapter:
    hardware_enabled = False
    def __init__(self, name, events):
        self.name, self.events = name, events
        self.speed = 0.0
        self.fail_write = None
        self.fail_stop = None

    def set_speed(self, speed):
        self.events.append((self.name, "write", speed))
        # Model partial application before failure.
        self.speed = speed
        if self.fail_write == "raise":
            raise RuntimeError("injected write")
        return self.fail_write is None

    def stop(self):
        self.events.append((self.name, "stop", 0.0))
        if self.fail_stop == "raise":
            raise RuntimeError("injected stop")
        if self.fail_stop:
            return False
        self.speed = 0.0
        return True

    def close(self):
        self.events.append((self.name, "close", 0.0))


def inject(motor):
    events = []
    motor.left = Adapter("left", events)
    motor.right = Adapter("right", events)
    return events


class CoreActuatorTests(unittest.TestCase):
    def test_all_sources_partial_write_failure(self):
        for source in ("manual", "manual_assist", "ai", "other"):
            for side in ("left", "right"):
                for kind in ("false", "raise"):
                    with self.subTest(source=source, side=side, kind=kind):
                        motor = MotorService(hardware_enabled=False)
                        events = inject(motor)
                        try:
                            motor.update(.1, .2, control_source="manual")
                            token = motor._manual_lease_id
                            events.clear()
                            getattr(motor, side).fail_write = kind
                            with self.assertRaises(RuntimeError):
                                motor.update(.1, .3, control_source=source)
                            self.assertEqual(events[-2:], [("left", "stop", 0.), ("right", "stop", 0.)])
                            if side == "left":
                                self.assertFalse(any(e[0]=="right" and e[1]=="write" for e in events))
                            self.assertEqual((motor.left.speed, motor.right.speed), (0., 0.))
                            status = motor.status()
                            self.assertTrue(status["actuator_fault_latched"])
                            self.assertTrue(status["adapter_output_confirmed"])
                            self.assertEqual(status["adapter_accepted_output"], {"left":0., "right":0.})
                            self.assertIsNone(status["physical_readback"])
                            self.assertFalse(motor.renew_manual_lease(token))
                            self.assertTrue(motor.stop())
                            events.clear()
                            with self.assertRaises(RuntimeError):
                                motor.update(0., .2, control_source="ai")
                            self.assertEqual(events, [])
                        finally:
                            motor.close()

    def test_both_stops_attempted_unknown_then_confirmed(self):
        for side in ("left", "right"):
            for kind in ("false", "raise"):
                with self.subTest(side=side, kind=kind):
                    motor = MotorService(hardware_enabled=False)
                    events = inject(motor)
                    try:
                        motor.update(0., .4)
                        getattr(motor, side).fail_stop = kind
                        events.clear()
                        self.assertFalse(motor.stop())
                        self.assertEqual(events, [("left", "stop", 0.), ("right", "stop", 0.)])
                        self.assertTrue(motor.status()["neutral_unconfirmed"])
                        self.assertIsNone(motor.status()["adapter_accepted_output"])
                        with self.assertRaises(RuntimeError):
                            motor.update(0., .4)
                        getattr(motor, side).fail_stop = None
                        self.assertTrue(motor.stop())
                        self.assertFalse(motor.status()["neutral_unconfirmed"])
                        # Preserve ordinary STOP recovery; D01 motion-fault recovery is not implemented.
                        motor.update(0., .1)
                    finally:
                        motor.close()

    def test_virtual_sink_rejects_motion_and_neutral(self):
        for failure in ("false", "raise"):
            with self.subTest(failure=failure):
                outputs = []
                def sink(payload):
                    outputs.append((payload["left_hardware"], payload["right_hardware"]))
                    if failure == "raise":
                        raise RuntimeError("sink failure")
                    return False
                motor = MotorService(hardware_enabled=False, output_sink=sink)
                events = inject(motor)
                try:
                    with self.assertRaises(RuntimeError):
                        motor.update(0., .3, control_source="ai")
                    self.assertEqual(outputs, [(.3,.3), (0.,0.)])
                    self.assertEqual(events[-2:], [("left","stop",0.), ("right","stop",0.)])
                    self.assertTrue(motor.status()["actuator_fault_latched"])
                    self.assertIsNone(motor.status()["adapter_accepted_output"])
                    self.assertFalse(motor.stop())
                    motor.output_sink = lambda payload: outputs.append((payload["left_hardware"],payload["right_hardware"]))
                    self.assertTrue(motor.stop())
                    self.assertTrue(motor.output_inhibited())
                finally:
                    motor.close()

    def test_timed_stop_failure_not_success(self):
        motor = MotorService(hardware_enabled=False)
        inject(motor)
        try:
            motor.left.fail_stop = "false"
            result = motor.run_timed_drive(throttle=.2, duration=.05)
            self.assertFalse(result["ok"])
            self.assertTrue(result["motor"]["neutral_unconfirmed"])
        finally:
            motor.close()

    def test_fake_pwm_both_neutral_attempts(self):
        motor = MotorService(hardware_enabled=False)
        try:
            driver = motor.left
            driver.hardware_enabled = True  # only fake PWM objects, no GPIO
            driver.pwm_forward, driver.pwm_reverse = Mock(), Mock()
            driver.pwm_forward.ChangeDutyCycle.side_effect = RuntimeError("injected PWM")
            self.assertFalse(driver.stop())
            driver.pwm_reverse.ChangeDutyCycle.assert_called_once_with(0.)
            driver.hardware_enabled = False
        finally:
            motor.close()

    def test_http_fault_revokes_authority_and_blocks_drive(self):
        with tempfile.TemporaryDirectory() as root:
            app = create_app(hardware_enabled=False, runtime_root=root)
            services = app.config["pisd_services"]
            motor, ai = services["motor"], services["ai_drive"]
            fence = app.config["pisd_authority_fence"]
            events = inject(motor)
            client = app.test_client()
            ack = {"safety_ack": True, "enable_motor_output": True}
            try:
                claim = client.post("/api/v17/authority/claim", json=ack)
                self.assertEqual(claim.status_code, 200)
                token = claim.get_json()["authority_token"]
                motor.right.fail_write = "false"
                res = client.post("/api/control/manual", json=dict(ack, throttle=.3),
                                  headers={"X-PiSD-V17":"1", "X-PiSD-Authority":token,
                                           "X-PiSD-Sequence":"1"})
                self.assertFalse(res.get_json()["ok"])
                self.assertTrue(res.get_json()["motor"]["actuator_fault_latched"])
                self.assertIsNone(fence.token)
                self.assertEqual(client.post("/api/control/stop", json={}).status_code, 200)
                self.assertEqual(client.post("/api/v17/authority/claim", json=ack).status_code, 503)
                with patch.object(ai, "_ensure_model_ready_for_run") as prepare:
                    result = ai.start(services["camera"], motor, mode="drive", safety_ack=True)
                    self.assertFalse(result["ok"])
                    prepare.assert_not_called()
                self.assertEqual((motor.left.speed, motor.right.speed), (0.,0.))
            finally:
                client.post("/api/control/stop", json={})
                ai.close()
                motor.close()
                services["camera"].stop()


if __name__ == "__main__":
    unittest.main()
