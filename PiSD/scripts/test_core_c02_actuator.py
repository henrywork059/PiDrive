"""C02 provisional fault containment: fake adapters and hardware-disabled HTTP."""
import tempfile
import subprocess
import sys
import threading
import time
import unittest
from unittest.mock import Mock, patch

from pisd.app import create_app
from pisd.services.motor_service import MotorService, StaleOutputGeneration
from pisd.services.ai_drive_service import AIDriveService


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

    def test_timed_cleanup_never_stops_new_owner(self):
        for method, args in (("run_timed_drive", {"throttle": .2, "duration": .05}),
                             ("test_motor_channel", {"side": "left", "speed": .2, "duration": .05})):
            with self.subTest(method=method):
                motor = MotorService(hardware_enabled=False)
                events = inject(motor)
                entered, release = threading.Event(), threading.Event()
                results = []
                original = motor.stop_if_generation
                def held(generation):
                    entered.set()
                    if not release.wait(3):
                        raise RuntimeError("test barrier timeout")
                    return original(generation)
                thread = threading.Thread(target=lambda: results.append(getattr(motor, method)(**args)))
                try:
                    with patch.object(motor, "stop_if_generation", side_effect=held):
                        thread.start()
                        self.assertTrue(entered.wait(2))
                        motor.update(0., .4, control_source="other")
                        snapshot = list(events)
                        release.set()
                        thread.join(4)
                    self.assertFalse(thread.is_alive())
                    self.assertEqual(len(results), 1)
                    self.assertFalse(results[0]["ok"])
                    self.assertIn("superseded", results[0]["message"])
                    self.assertEqual(events, snapshot)
                    self.assertEqual((motor.left.speed, motor.right.speed), (.4,.4))
                finally:
                    release.set()
                    if thread.ident is not None:
                        thread.join(4)
                    motor.close()

    def test_stale_ai_generation_cannot_write_or_stop_new_owner(self):
        motor = MotorService(hardware_enabled=False)
        events = inject(motor)
        try:
            initial = motor.output_generation()
            left, right, owned, status = motor.commit_ai_generation(initial, steering=0., throttle=.2)
            self.assertEqual((left,right), (.2,.2))
            self.assertEqual(status["output_generation"], owned)
            self.assertTrue(motor.stop())
            motor.update(0., .3, control_source="manual")
            snapshot = list(events)
            with self.assertRaises(StaleOutputGeneration):
                motor.commit_ai_generation(owned, steering=0., throttle=.8)
            self.assertIsNone(motor.stop_if_generation(owned))
            self.assertEqual(events, snapshot)
            self.assertEqual((motor.left.speed, motor.right.speed), (.3,.3))
        finally:
            motor.close()

    def test_held_real_ai_service_result_cannot_reenergize_or_stop_new_output(self):
        with tempfile.TemporaryDirectory() as root:
            ai = AIDriveService(root)
            motor = MotorService(hardware_enabled=False)
            events = inject(motor)
            entered, release = threading.Event(), threading.Event()
            results = []
            ai._ensure_model_ready_for_run = lambda: None
            ai._get_frame_info = lambda _: (b"fixture", 1, "", 7)
            def prediction(_):
                entered.set()
                if not release.wait(3):
                    raise RuntimeError("test barrier timeout")
                return .1, .4
            ai._predict_from_jpeg = prediction
            ai._running = True
            ai._mode = "drive"
            ai._drive_output_enabled = True
            ai._drive_motor_generation = motor.output_generation()
            thread = threading.Thread(target=lambda: results.append(ai.predict_once(object(), motor, drive=True)))
            try:
                thread.start()
                self.assertTrue(entered.wait(2))
                self.assertTrue(motor.stop())
                motor.update(0., .3, control_source="other")
                snapshot = list(events)
                release.set()
                thread.join(4)
                self.assertFalse(thread.is_alive())
                self.assertFalse(results[0]["ok"])
                self.assertFalse(ai.status()["drive_output_enabled"])
                self.assertEqual(events, snapshot)
                self.assertEqual((motor.left.speed, motor.right.speed), (.3,.3))
            finally:
                release.set()
                if thread.ident is not None:
                    thread.join(4)
                ai.close()
                motor.close()

    def test_v17_manual_throttle_release_fences_held_result_and_preserves_fresh_press(self):
        with tempfile.TemporaryDirectory() as root:
            ai = AIDriveService(root, {"output_mode":"steering_manual_throttle",
                                      "max_throttle":.2,"steering_smoothing":0})
            motor = MotorService(hardware_enabled=False)
            events = inject(motor)
            entered, release = threading.Event(), threading.Event()
            results = []
            frame = [1]
            ai._ensure_model_ready_for_run = lambda: None
            ai._get_frame_info = lambda _: (b"fixture", frame[0], "", 7)
            def prediction(_):
                entered.set()
                if not release.wait(3):
                    raise RuntimeError("test barrier timeout")
                return 0., .4
            ai._predict_from_jpeg = prediction
            ai._running, ai._mode, ai._drive_output_enabled = True, "drive", True
            ai._drive_motor_generation = motor.output_generation()
            thread = threading.Thread(target=lambda: results.append(ai.predict_once(object(), motor, drive=True)))
            try:
                self.assertTrue(ai.set_manual_throttle(.5,motor)["ok"])
                thread.start()
                self.assertTrue(entered.wait(2))
                generation = motor.output_generation()
                self.assertTrue(ai.set_manual_throttle(0,motor)["ok"])
                self.assertEqual((motor.left.speed,motor.right.speed),(0.,0.))
                self.assertGreater(motor.output_generation(),generation)
                self.assertEqual(ai._drive_motor_generation,motor.output_generation())
                self.assertTrue(ai.set_manual_throttle(.5,motor)["ok"])
                snapshot = list(events)
                release.set()
                thread.join(4)
                self.assertFalse(thread.is_alive())
                self.assertTrue(results[0]["ok"],results)
                self.assertTrue(results[0]["prediction_discarded"])
                self.assertEqual(events,snapshot)
                frame[0] = 2
                fresh = ai.predict_once(object(),motor,drive=True)
                self.assertTrue(fresh["ok"],fresh)
                self.assertAlmostEqual(motor.left.speed,.1)
                self.assertAlmostEqual(motor.right.speed,.1)
                old = ai._drive_motor_generation
                self.assertTrue(motor.stop())
                motor.update(0.,.3,control_source="other")
                snapshot = list(events)
                self.assertEqual(motor.neutralize_ai_generation(old),(None,None))
                self.assertEqual(events,snapshot)
                self.assertEqual((motor.left.speed,motor.right.speed),(.3,.3))
            finally:
                release.set()
                if thread.ident is not None:
                    thread.join(4)
                ai.close()
                motor.close()

    def test_ai_unknown_output_report_retains_fault(self):
        with tempfile.TemporaryDirectory() as root:
            ai = AIDriveService(root)
            motor = MotorService(hardware_enabled=False)
            inject(motor)
            ai._ensure_model_ready_for_run = lambda: None
            ai._get_frame_info = lambda _: (b"fixture", 1, "", 7)
            ai._predict_from_jpeg = lambda _: (.1, .4)
            ai._running, ai._mode, ai._drive_output_enabled = True, "drive", True
            ai._drive_motor_generation = motor.output_generation()
            motor.right.fail_write = "false"
            motor.right.fail_stop = "false"
            try:
                result = ai.predict_once(object(), motor, drive=True)
                self.assertFalse(result["ok"])
                status = ai.status()
                self.assertFalse(status["drive_output_enabled"])
                self.assertTrue(status["last_actuator_fault"]["neutral_unconfirmed"])
                self.assertIsNone(status["last_actuator_fault"]["adapter_accepted_output"])
                self.assertFalse(status["last_motor_output"]["adapter_output_confirmed"])
            finally:
                ai.close()
                motor.right.fail_stop = None
                motor.close()

    def test_rebuild_refuses_failed_old_close_without_replacement(self):
        motor = MotorService(hardware_enabled=False)
        events = inject(motor)
        left, right = motor.left, motor.right
        old_config = motor.config.as_dict()
        try:
            with patch.object(left, "close", side_effect=RuntimeError("close failure")), \
                 patch.object(right, "close", wraps=right.close) as other, \
                 patch("pisd.services.motor_service._MotorDriver") as replacement:
                with self.assertRaisesRegex(RuntimeError, "rebuild refused"):
                    motor.apply_settings({"pwm_frequency_hz": 1200})
                other.assert_called_once()
                replacement.assert_not_called()
            self.assertEqual(motor.config.as_dict(), old_config)
            self.assertIs(motor.left, left)
            self.assertIs(motor.right, right)
            self.assertTrue(motor.output_inhibited())
            self.assertIsNone(motor.status()["adapter_accepted_output"])
            with self.assertRaises(RuntimeError):
                motor.update(0., .2)
        finally:
            motor.close()

    def test_partial_initialization_uses_fake_gpio_and_inhibits_both_sides(self):
        gpio = Mock()
        pwms = [Mock() for _ in range(4)]
        pwms[1].start.side_effect = RuntimeError("partial initialization")
        gpio.PWM.side_effect = pwms
        with patch("pisd.services.motor_service.GPIO", gpio), \
             patch("pisd.services.motor_service.GPIO_AVAILABLE", True):
            motor = MotorService(hardware_enabled=True)
            try:
                self.assertTrue(motor.output_inhibited())
                self.assertFalse(motor.hardware_enabled)
                self.assertIsNone(motor.status()["adapter_accepted_output"])
                for pwm in pwms:
                    pwm.ChangeDutyCycle.assert_called_with(0.)
                    pwm.stop.assert_called()
                calls = [p.ChangeDutyCycle.call_count for p in pwms]
                with self.assertRaises(RuntimeError):
                    motor.update(0., .3)
                self.assertEqual([p.ChangeDutyCycle.call_count for p in pwms], calls)
            finally:
                motor.close()
            gpio.cleanup.assert_called_once()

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

    def test_d01_explicit_recovery_requires_fresh_authority(self):
        with tempfile.TemporaryDirectory() as root:
            app = create_app(hardware_enabled=False, runtime_root=root, qualify_actuator_recovery=True)
            services = app.config["pisd_services"]
            motor, ai = services["motor"], services["ai_drive"]
            fence = app.config["pisd_authority_fence"]
            events = inject(motor)
            client = app.test_client()
            ack = {"safety_ack": True, "enable_motor_output": True}
            def headers(token, seq):
                return {"X-PiSD-V17":"1", "X-PiSD-Authority":token, "X-PiSD-Sequence":str(seq)}
            def request_data():
                status = motor.status()
                return {"confirm":True, "fault_generation":status["actuator_fault_generation"],
                        "output_generation":status["output_generation"],
                        "recovery_session":status["actuator_recovery_session"]}
            recover = "/api/safety/actuator-recover"
            try:
                token = client.post("/api/v17/authority/claim", json=ack).get_json()["authority_token"]
                motor.right.fail_write = "false"
                self.assertFalse(client.post("/api/control/manual", json=dict(ack, throttle=.3),
                                             headers=headers(token,1)).get_json()["ok"])
                self.assertTrue(motor.status()["actuator_fault_latched"])
                self.assertIsNone(fence.token)
                self.assertTrue(motor.stop())
                old = request_data()
                self.assertTrue(motor.stop())
                self.assertEqual(client.post(recover, json=old).status_code,409)
                self.assertEqual(client.post(recover,json=dict(request_data(),confirm="true")).status_code,403)
                self.assertEqual(client.post(recover,json=dict(request_data(),recovery_session="foreign")).status_code,409)
                self.assertEqual(client.post(recover,json=request_data(),headers=headers(token,2)).status_code,409)
                with fence.lock:
                    fence.busy += 1
                try:
                    self.assertEqual(client.post(recover,json=request_data()).status_code,409)
                finally:
                    with fence.lock:
                        fence.busy -= 1
                with ai._lock:
                    ai._camera_frame_fault_latched = True
                self.assertEqual(client.post(recover,json=request_data()).status_code,409)
                self.assertTrue(ai.safety_status()["latched"])
                with ai._lock:
                    ai._camera_frame_fault_latched = False  # isolate the injected independent interlock
                motor.right.fail_write = None
                motor.left.fail_stop = "false"
                self.assertEqual(client.post(recover,json=request_data()).status_code,409)
                self.assertIsNone(motor.status()["adapter_accepted_output"])
                self.assertTrue(motor.output_inhibited())
                motor.left.fail_stop = None
                self.assertTrue(motor.stop())
                stale_generation = motor.output_generation()
                events.clear()
                response = client.post(recover,json=request_data())
                self.assertEqual(response.status_code,200,response.get_json())
                self.assertTrue(response.get_json()["fresh_authority_required"])
                self.assertEqual(events,[("left","stop",0.),("right","stop",0.)])
                self.assertFalse(motor.output_inhibited())
                self.assertIsNone(fence.token)
                self.assertEqual(motor.status()["adapter_accepted_output"],{"left":0.,"right":0.})
                self.assertIsNone(motor.status()["physical_readback"])
                with self.assertRaises(StaleOutputGeneration):
                    motor.commit_ai_generation(stale_generation, steering=0., throttle=.3)
                events.clear()
                self.assertEqual(client.post("/api/control/manual",json=dict(ack,throttle=.3)).status_code,409)
                self.assertEqual(client.post("/api/control/manual",json=dict(ack,throttle=.3),
                                             headers=headers(token,3)).status_code,409)
                self.assertEqual(events,[])
                with self.assertRaises(StaleOutputGeneration):
                    motor.update(0.,.4,control_source="manual")
                self.assertEqual(events,[])
                fresh = client.post("/api/v17/authority/claim",json=ack)
                self.assertEqual(fresh.status_code,200)
                new_token = fresh.get_json()["authority_token"]
                self.assertNotEqual(new_token,token)
                with self.assertRaises(StaleOutputGeneration):
                    motor.update(0.,.4,control_source="manual")
                with self.assertRaises(StaleOutputGeneration):
                    motor.commit_ai_generation(motor.output_generation(),steering=0.,throttle=.4)
                self.assertTrue(client.post("/api/control/manual",json=dict(ack,throttle=.2),
                                            headers=headers(new_token,1)).get_json()["ok"])
                self.assertEqual((motor.left.speed,motor.right.speed),(.2,.2))
            finally:
                client.post("/api/control/stop",json={})
                ai.close()
                motor.close()
                services["camera"].stop()

    def test_d01_lifecycle_failure_cannot_be_cleared_by_stop_or_recover(self):
        motor = MotorService(hardware_enabled=False,qualify_actuator_recovery=True)
        inject(motor)
        try:
            with patch.object(motor.left,"close",side_effect=RuntimeError("close failure")):
                with self.assertRaisesRegex(RuntimeError,"rebuild refused"):
                    motor.apply_settings({"pwm_frequency_hz":1200})
            self.assertTrue(motor.stop())
            status = motor.status()
            self.assertTrue(status["actuator_lifecycle_fault"])
            ok, _ = motor._recover_simulated_motion_fault(
                fault_generation=status["actuator_fault_generation"],output_generation=status["output_generation"],
                recovery_session=status["actuator_recovery_session"])
            self.assertFalse(ok)
            self.assertTrue(motor.output_inhibited())
        finally:
            motor.close()

    def test_d01_scope_disabled_by_default_and_no_hardware_or_shared_workspace(self):
        with self.assertRaises(ValueError):
            create_app(hardware_enabled=True,qualify_actuator_recovery=True)
        with self.assertRaises(ValueError):
            create_app(hardware_enabled=False,qualify_actuator_recovery=True)
        with tempfile.TemporaryDirectory() as root:
            app = create_app(hardware_enabled=False,runtime_root=root)
            services = app.config["pisd_services"]
            try:
                self.assertEqual(app.test_client().post("/api/safety/actuator-recover",json={"confirm":True}).status_code,403)
            finally:
                services["ai_drive"].close()
                services["motor"].close()
                services["camera"].stop()

    def test_d01_crash_restart_same_workspace_fails_closed(self):
        with tempfile.TemporaryDirectory() as root:
            child = """
import os, sys
from pisd.app import create_app
app = create_app(hardware_enabled=False, runtime_root=sys.argv[1], qualify_actuator_recovery=True)
motor = app.config["pisd_services"]["motor"]
client = app.test_client()
ack = {"safety_ack":True,"enable_motor_output":True}
token = client.post("/api/v17/authority/claim",json=ack).get_json()["authority_token"]
motor.output_sink = lambda payload: False
result = client.post("/api/control/manual",json=dict(ack,throttle=.3),
    headers={"X-PiSD-V17":"1","X-PiSD-Authority":token,"X-PiSD-Sequence":"1"})
assert not result.get_json()["ok"] and motor.status()["actuator_fault_latched"]
os._exit(0)
"""
            subprocess.run([sys.executable,"-c",child,root],check=True,timeout=30)
            for opt_in in (False,True):
                with self.assertRaisesRegex(RuntimeError,"restart recovery is not qualified"):
                    create_app(hardware_enabled=False,runtime_root=root,qualify_actuator_recovery=opt_in)

    def test_d01_concurrent_direct_motion_and_duplicate_recovery(self):
        with tempfile.TemporaryDirectory() as root:
            app = create_app(hardware_enabled=False,runtime_root=root,qualify_actuator_recovery=True)
            services = app.config["pisd_services"]
            motor = services["motor"]
            events = inject(motor)
            client = app.test_client()
            ack = {"safety_ack":True,"enable_motor_output":True}
            errors, results = [], []
            entered, release, direct_started = threading.Event(), threading.Event(), threading.Event()
            workers = []
            try:
                token = client.post("/api/v17/authority/claim",json=ack).get_json()["authority_token"]
                motor.right.fail_write = "false"
                reply = client.post("/api/control/manual",json=dict(ack,throttle=.3),
                                    headers={"X-PiSD-V17":"1","X-PiSD-Authority":token,"X-PiSD-Sequence":"1"})
                self.assertFalse(reply.get_json()["ok"])
                motor.right.fail_write = None
                self.assertTrue(motor.stop())
                status = motor.status()
                payload = {"confirm":True,"fault_generation":status["actuator_fault_generation"],
                           "output_generation":status["output_generation"],
                           "recovery_session":status["actuator_recovery_session"]}
                old_stop = motor.left.stop
                def held_stop():
                    entered.set()
                    if not release.wait(5):
                        raise RuntimeError("recovery barrier timeout")
                    return old_stop()
                def recover():
                    try:
                        results.append(app.test_client().post("/api/safety/actuator-recover",json=payload).status_code)
                    except Exception as exc:
                        errors.append(repr(exc))
                def direct():
                    direct_started.set()
                    try:
                        motor.update(0.,.9,control_source="manual")
                    except StaleOutputGeneration:
                        results.append("direct_rejected")
                    except Exception as exc:
                        errors.append(repr(exc))
                    else:
                        errors.append("direct motion accepted")
                events.clear()
                with patch.object(motor.left,"stop",side_effect=held_stop):
                    workers = [threading.Thread(target=recover),threading.Thread(target=direct),
                               threading.Thread(target=recover)]
                    workers[0].start()
                    self.assertTrue(entered.wait(5))
                    workers[1].start()
                    self.assertTrue(direct_started.wait(5))
                    workers[2].start()
                    release.set()
                    for worker in workers:
                        worker.join(5)
                        self.assertFalse(worker.is_alive())
                self.assertEqual(errors,[])
                self.assertCountEqual(results,[200,409,"direct_rejected"])
                self.assertEqual(events,[("left","stop",0.),("right","stop",0.)])
                self.assertEqual(motor.status()["adapter_accepted_output"],{"left":0.,"right":0.})
            finally:
                release.set()
                for worker in workers:
                    if worker.ident is not None:
                        worker.join(5)
                client.post("/api/control/stop",json={})
                services["ai_drive"].close()
                motor.close()
                services["camera"].stop()

    def test_d01_scoped_ai_start_and_fault_recovery(self):
        with tempfile.TemporaryDirectory() as root:
            app = create_app(hardware_enabled=False,runtime_root=root,qualify_actuator_recovery=True)
            services = app.config["pisd_services"]
            motor, ai, camera = services["motor"],services["ai_drive"],services["camera"]
            inject(motor)
            client = app.test_client()
            ack = {"safety_ack":True,"enable_motor_output":True}
            seq = iter(range(1,10000))
            first_output = threading.Event()
            ai._ensure_model_ready_for_run = lambda: None
            ai._get_frame_info = lambda _: (b"fixture",next(seq),"",7)
            ai._predict_from_jpeg = lambda _: (0.,.4)
            ai._model_ready = True
            def sink(payload):
                if payload["left_hardware"] != 0. or payload["right_hardware"] != 0.:
                    first_output.set()
                return True
            motor.output_sink = sink
            try:
                token = client.post("/api/v17/authority/claim",json=ack).get_json()["authority_token"]
                with patch.object(camera,"start",return_value=(True,"fixture")):
                    start = client.post("/api/ai/start",json=dict(ack,mode="drive"),
                                        headers={"X-PiSD-V17":"1","X-PiSD-Authority":token,"X-PiSD-Sequence":"1"})
                    self.assertTrue(start.get_json()["ok"],start.get_json())
                    self.assertTrue(first_output.wait(2))
                    with motor._lock:
                        self.assertGreater(motor.left.speed,0.)
                        motor.right.fail_write = "false"
                    until = time.monotonic()+3
                    while not motor.status()["actuator_fault_latched"] and time.monotonic()<until:
                        time.sleep(.01)
                    self.assertTrue(motor.status()["actuator_fault_latched"])
                    self.assertEqual((motor.left.speed,motor.right.speed),(0.,0.))
                self.assertEqual(client.post("/api/control/stop",json={}).status_code,200)
                motor.right.fail_write = None
                status = motor.status()
                reply = client.post("/api/safety/actuator-recover",json={
                    "confirm":True,"fault_generation":status["actuator_fault_generation"],
                    "output_generation":status["output_generation"],
                    "recovery_session":status["actuator_recovery_session"]})
                self.assertEqual(reply.status_code,200,reply.get_json())
                self.assertFalse(ai.status()["drive_output_enabled"])
                self.assertEqual((motor.left.speed,motor.right.speed),(0.,0.))
            finally:
                client.post("/api/control/stop",json={})
                ai.close()
                motor.close()
                camera.stop()


if __name__ == "__main__":
    unittest.main()
