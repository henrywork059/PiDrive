"""C03 hardware-disabled prototype tests; durations are test fixtures, not D02."""
import tempfile
from unittest.mock import patch
import threading
import time
import unittest

from pisd.core.ai_progress_watchdog import ProvisionalAIProgressWatchdog, ProgressRejected
from pisd.services.motor_service import MotorService, StaleOutputGeneration
from pisd.app import create_app


class Clock:
    def __init__(self):
        self.now = 1000

    def __call__(self):
        return self.now


class PrototypeWatchdogTests(unittest.TestCase):
    def make_session(self, *, clock=None, budget=100, worker=False):
        outputs = []
        def sink(payload):
            outputs.append((payload["left_hardware"], payload["right_hardware"]))
        motor = MotorService(hardware_enabled=False, output_sink=sink)
        clock = clock or Clock()
        self.addCleanup(motor.close)
        wd = ProvisionalAIProgressWatchdog(motor, test_budget_ns=budget, clock=clock)
        self.addCleanup(wd.close)
        gen = wd.begin_test_session(worker=worker)
        return motor, wd, clock, gen, outputs

    def fresh(self, wd, clock, gen, seq=1):
        return wd.commit(generation=gen, frame_seq=seq, steering=0., throttle=.3,
                         reused=False, inference_started_ns=clock()-1,
                         inference_finished_ns=clock())

    def test_no_default_budget_or_hardware_activation(self):
        motor = MotorService(hardware_enabled=False)
        self.addCleanup(motor.close)
        with self.assertRaises(TypeError):
            ProvisionalAIProgressWatchdog(motor)
        for invalid in (None, False, 0, -1, 1.0):
            with self.subTest(invalid=invalid):
                with self.assertRaises(ValueError):
                    ProvisionalAIProgressWatchdog(motor, test_budget_ns=invalid)
        motor.requested_hardware = True  # simulation-only service, no GPIO
        with self.assertRaises(ValueError):
            ProvisionalAIProgressWatchdog(motor, test_budget_ns=100)
        motor.requested_hardware = False

    def test_startup_expiry_and_no_rearm(self):
        motor, wd, clock, gen, outputs = self.make_session()
        self.assertEqual(outputs, [])
        with self.assertRaises(ProgressRejected):
            wd.commit(generation=gen, frame_seq=1, steering=0., throttle=.3, reused=True)
        clock.now += 100
        self.assertFalse(wd.poll())
        self.assertEqual(outputs, [(0.,0.)])
        self.assertTrue(wd.status()["neutral_confirmed"])
        with self.assertRaises(ProgressRejected):
            self.fresh(wd, clock, gen)
        with self.assertRaises(ProgressRejected):
            wd.begin_test_session()
        self.assertEqual(outputs, [(0.,0.)])

    def test_only_fresh_advancing_success_extends_deadline(self):
        motor, wd, clock, gen, outputs = self.make_session()
        clock.now += 10
        result = self.fresh(wd, clock, gen)
        gen = result[2]
        deadline = wd.status()["deadline_ns"]
        self.assertEqual(deadline, 1110)
        clock.now += 10
        with self.assertRaises(ProgressRejected):
            self.fresh(wd, clock, gen, seq=1)
        result = wd.commit(generation=gen, frame_seq=1, steering=0., throttle=.3, reused=True)
        gen = result[2]
        self.assertEqual(wd.status()["deadline_ns"], deadline)
        clock.now += 20
        result = self.fresh(wd, clock, gen, seq=2)
        self.assertEqual(wd.status()["deadline_ns"], 1140)
        self.assertEqual(outputs, [(.3,.3)] * 3)

    def test_late_result_fenced_at_deadline_without_worker(self):
        motor, wd, clock, gen, outputs = self.make_session()
        clock.now += 10
        gen = self.fresh(wd, clock, gen)[2]
        clock.now = 1110
        with self.assertRaises(ProgressRejected):
            self.fresh(wd, clock, gen, seq=2)
        self.assertEqual(outputs, [(.3,.3),(0.,0.)])
        self.assertEqual(wd.status()["state"], "expired")

    def test_superseded_generation_never_stops_new_owner(self):
        motor, wd, clock, gen, outputs = self.make_session()
        clock.now += 10
        gen = self.fresh(wd, clock, gen)[2]
        motor.stop()
        motor.update(0., .4, control_source="other")
        snapshot = list(outputs)
        clock.now += 1000
        self.assertFalse(wd.poll())
        with self.assertRaises(ProgressRejected):
            self.fresh(wd, clock, gen, seq=2)
        wd.close()
        self.assertEqual(outputs, snapshot)
        self.assertEqual(motor.status()["adapter_accepted_output"], {"left":.4,"right":.4})

    def test_failed_commit_cannot_renew_and_unknown_stop_is_explicit(self):
        motor, wd, clock, gen, outputs = self.make_session()
        clock.now += 10
        gen = self.fresh(wd, clock, gen)[2]
        motor.left.stop = lambda: False
        clock.now += 100
        self.assertFalse(wd.poll())
        self.assertFalse(wd.status()["neutral_confirmed"])
        self.assertIsNone(motor.status()["adapter_accepted_output"])
        with self.assertRaises(ProgressRejected):
            self.fresh(wd, clock, gen, seq=2)

    def test_failed_motion_commit_revokes_prototype_session(self):
        motor, wd, clock, gen, outputs = self.make_session()
        clock.now += 10
        motor.right.set_speed = lambda value: False
        with self.assertRaises(RuntimeError):
            self.fresh(wd, clock, gen)
        self.assertEqual(wd.status()["state"], "commit_failed")
        self.assertIsNone(wd.status()["deadline_ns"])
        self.assertTrue(motor.status()["actuator_fault_latched"])
        self.assertEqual(outputs, [(0.,0.)])

    def test_independent_worker_expires_while_inference_is_held(self):
        # Explicit TEST ONLY duration. Neither configured nor used by PiSD.
        motor, wd, clock, gen, outputs = self.make_session(
            clock=time.monotonic_ns, budget=300_000_000, worker=True)
        gen = self.fresh(wd, clock, gen)[2]
        entered, release = threading.Event(), threading.Event()
        rejected = []
        def inference():
            started = clock()
            entered.set()
            release.wait(4)
            try:
                wd.commit(generation=gen, frame_seq=2, steering=0., throttle=.8,
                          reused=False, inference_started_ns=started,
                          inference_finished_ns=clock())
            except ProgressRejected:
                rejected.append(True)
        thread = threading.Thread(target=inference)
        thread.start()
        try:
            self.assertTrue(entered.wait(2))
            until = time.monotonic()+4
            while wd.status()["state"] == "armed" and time.monotonic()<until:
                time.sleep(.01)
            self.assertEqual(wd.status()["state"], "expired")
            self.assertTrue(wd.status()["neutral_confirmed"])
            self.assertEqual(outputs[-1], (0.,0.))
        finally:
            release.set()
            thread.join(4)
        self.assertFalse(thread.is_alive())
        self.assertEqual(rejected,[True])
        self.assertEqual(outputs, [(.3,.3),(0.,0.)])
        wd.close()
        self.assertFalse(wd.status()["worker_alive"])


class JournalTests(unittest.TestCase):
    def test_missing_crash_clean_and_corrupt(self):
        from pathlib import Path
        from pisd.core.recovery_journal import RecoveryJournal
        with tempfile.TemporaryDirectory() as root:
            first = RecoveryJournal(root)
            self.assertTrue(first.blocked)
            self.assertTrue(first.recover())
            first.close()
            second = RecoveryJournal(root)
            self.assertTrue(second.blocked)
            self.assertTrue(second.recover())
            self.assertTrue(second.finish(clean=True))
            third = RecoveryJournal(root)
            self.assertFalse(third.blocked)
            third.inhibit("fault")
            self.assertFalse(third.finish(clean=True))
            fourth = RecoveryJournal(root)
            self.assertTrue(fourth.blocked)
            fourth.close()
            (Path(root)/RecoveryJournal.DIRECTORY/"state.json").write_text("broken")
            fifth = RecoveryJournal(root)
            self.assertTrue(fifth.blocked)
            fifth.close()

    def test_exclusive_owner_and_write_failure(self):
        from pisd.core.recovery_journal import RecoveryJournal
        with tempfile.TemporaryDirectory() as root:
            journal = RecoveryJournal(root)
            try:
                with self.assertRaises(OSError):
                    RecoveryJournal(root)
                with patch.object(journal, "_write", side_effect=OSError("storage fault")):
                    self.assertFalse(journal.recover())
                    self.assertTrue(journal.blocked)
            finally:
                journal.close()


    def test_failed_clean_checkpoint_after_replace_inhibits_restart(self):
        from pisd.core.recovery_journal import RecoveryJournal
        with tempfile.TemporaryDirectory() as root:
            journal = RecoveryJournal(root)
            self.assertTrue(journal.recover())
            with patch.object(journal, "_sync_directory", side_effect=OSError("directory sync fault")):
                self.assertFalse(journal.finish(clean=True))
            self.assertTrue(journal.blocked)
            self.assertFalse(journal.path.exists())
            restarted = RecoveryJournal(root)
            try:
                self.assertTrue(restarted.blocked)
                self.assertTrue(restarted.recover())
            finally:
                restarted.close()

    def test_failed_startup_replace_invalidates_previous_clean(self):
        from pisd.core.recovery_journal import RecoveryJournal
        with tempfile.TemporaryDirectory() as root:
            first = RecoveryJournal(root)
            self.assertTrue(first.recover())
            self.assertTrue(first.finish(clean=True))
            with patch("pisd.core.recovery_journal.os.replace", side_effect=OSError("replace fault")):
                failed = RecoveryJournal(root)
                self.assertTrue(failed.blocked)
                self.assertFalse(failed.path.exists())
                failed.close()
            restarted = RecoveryJournal(root)
            try:
                self.assertTrue(restarted.blocked)
            finally:
                restarted.close()


class UnifiedManualWatchdogTests(unittest.TestCase):
    def test_manual_profile_press_release_and_expiry(self):
        clock = Clock()
        outputs = []
        motor = MotorService(hardware_enabled=False, qualify_actuator_recovery=True,
                             qualify_ai_watchdog=True,
                             output_sink=lambda p: outputs.append((p["left_hardware"], p["right_hardware"])))
        self.addCleanup(motor.close)
        self.assertTrue(motor._qualification_grant("isolated-test-claim"))
        motor._qualification_enter("isolated-test-claim")
        self.addCleanup(motor._qualification_leave)
        key = object()
        generation = motor._qualification_begin_ai(watchdog_key=key)
        wd = ProvisionalAIProgressWatchdog(motor, test_budget_ns=100, clock=clock,
                                          qualification_key=key, manual_profile=True)
        self.addCleanup(wd.close)
        self.assertEqual(wd.begin_test_session(), generation)
        def fresh(gen, seq, throttle):
            return wd.commit(generation=gen, frame_seq=seq, steering=0., throttle=throttle,
                             reused=False, inference_started_ns=clock()-1,
                             inference_finished_ns=clock())[2]
        clock.now += 10
        generation = fresh(generation, 1, 0.)
        deadline = wd.status()["deadline_ns"]
        old = generation
        generation, _ = wd.set_manual_input(generation, value=.3, timeout_ns=40)
        self.assertNotEqual(generation, old)
        self.assertEqual(wd.status()["deadline_ns"], deadline)
        self.assertEqual(outputs[-1], (0., 0.))
        with self.assertRaises(ProgressRejected):
            wd.commit(generation=old, frame_seq=1, steering=0., throttle=.3, reused=True)
        clock.now += 10
        generation = fresh(generation, 2, .3)
        self.assertEqual(outputs[-1], (.3, .3))
        old = generation
        deadline = wd.status()["deadline_ns"]
        generation, held = wd.set_manual_input(generation, value=0., timeout_ns=40)
        self.assertIsNone(held)
        self.assertNotEqual(generation, old)
        self.assertEqual(outputs[-1], (0., 0.))
        self.assertEqual(wd.status()["deadline_ns"], deadline)
        clock.now += 10
        generation = fresh(generation, 3, 0.)
        generation, held = wd.set_manual_input(generation, value=.2, timeout_ns=20)
        clock.now = held
        self.assertFalse(wd.poll())
        self.assertEqual(wd.status()["state"], "manual_expired")
        self.assertTrue(wd.status()["neutral_confirmed"])
        self.assertEqual(outputs[-1], (0., 0.))
        with self.assertRaises(ProgressRejected):
            wd.set_manual_input(generation, value=.2, timeout_ns=20)

    def test_manual_profile_requires_isolated_watchdog(self):
        motor = MotorService(hardware_enabled=False)
        self.addCleanup(motor.close)
        with self.assertRaises(ValueError):
            ProvisionalAIProgressWatchdog(motor, test_budget_ns=100, qualification_key=object(), manual_profile=True)


class IntegratedWatchdogTests(unittest.TestCase):
    def test_scope_and_profile(self):
        with self.assertRaises(ValueError):
            create_app(hardware_enabled=False, qualify_ai_watchdog=True)
        with self.assertRaises(ValueError):
            MotorService(hardware_enabled=False, qualify_ai_watchdog=True)
        with tempfile.TemporaryDirectory() as root:
            app = create_app(hardware_enabled=False, runtime_root=root, qualify_actuator_recovery=True, qualify_ai_watchdog=True)
            s = app.config["pisd_services"]
            ai, motor, camera = s["ai_drive"], s["motor"], s["camera"]
            try:
                ai.apply_settings({"update_hz": 10})
                result = ai.start(camera,motor,mode="drive",safety_ack=True,enable_motor_output=True)
                self.assertFalse(result["ok"])
                self.assertIn("20 Hz",result["message"])
                self.assertIsNone(ai.status()["qualification_watchdog"])
            finally:
                ai.close()
                motor.close()
                camera.stop()

    def exercise_held(self, startup=False):
        with tempfile.TemporaryDirectory() as root:
            app = create_app(hardware_enabled=False,runtime_root=root,qualify_actuator_recovery=True,qualify_ai_watchdog=True)
            services = app.config["pisd_services"]
            ai,motor,camera = services["ai_drive"],services["motor"],services["camera"]
            client=app.test_client()
            ack={"safety_ack":True,"enable_motor_output":True}
            entered,release=threading.Event(),threading.Event()
            outputs=[]
            motor.output_sink=lambda p: outputs.append((p["left_hardware"],p["right_hardware"]))
            seq=iter(range(1,1000))
            ai._ensure_model_ready_for_run=lambda:None
            ai._model_ready=True
            ai._get_frame_info=lambda _: (b"fixture",next(seq),"",7)
            calls=0
            def infer(_):
                nonlocal calls
                calls+=1
                if startup or calls>1:
                    entered.set()
                    if not release.wait(5):
                        raise RuntimeError("test barrier timeout")
                return 0.,.3
            ai._predict_from_jpeg=infer
            token=client.post("/api/v17/authority/claim",json=ack).get_json()["authority_token"]
            headers={"X-PiSD-V17":"1","X-PiSD-Authority":token,"X-PiSD-Sequence":"1"}
            try:
                with patch.object(camera,"start",return_value=(True,"fixture")):
                    response=client.post("/api/ai/start",json=dict(ack,mode="drive"),headers=headers)
                self.assertTrue(response.get_json()["ok"],response.get_json())
                self.assertTrue(entered.wait(3))
                with self.assertRaises(StaleOutputGeneration):
                    motor.commit_ai_generation(motor.output_generation(),steering=0.,throttle=.8)
                before=ai.status()["qualification_watchdog"]
                self.assertEqual(before["budget_ns"],200_000_000)
                self.assertTrue(startup or any(l or r for l,r in outputs))
                if startup:
                    self.assertFalse(any(l or r for l,r in outputs))
                client.post("/api/v17/authority/renew",headers={"X-PiSD-Authority":token})
                limit=time.monotonic()+3
                while ai.status()["qualification_watchdog"]["state"]=="armed" and time.monotonic()<limit:
                    time.sleep(.005)
                expired=ai.status()["qualification_watchdog"]
                self.assertEqual(expired["state"],"expired")
                self.assertTrue(expired["neutral_confirmed"])
                self.assertEqual(expired["terminal_deadline_ns"],before["deadline_ns"])
                self.assertGreaterEqual(expired["expired_at_ns"],expired["terminal_deadline_ns"])
                self.assertLessEqual(expired["stop_finished_at_ns"]-expired["terminal_deadline_ns"],50_000_000)
                self.assertEqual(outputs[-1],(0.,0.))
                count=len(outputs)
                self.assertEqual(client.post("/api/v17/authority/renew",headers={"X-PiSD-Authority":token}).status_code,409)
                release.set()
                until=time.monotonic()+3
                while ai.status()["running"] and time.monotonic()<until:
                    time.sleep(.01)
                self.assertFalse(ai.status()["running"])
                self.assertFalse(any(l or r for l,r in outputs[count:]))
                self.assertFalse(ai.status()["drive_output_enabled"])
            finally:
                release.set()
                client.post("/api/control/stop",json={})
                ai.close()
                motor.close()
                camera.stop()

    def test_startup_expiry_independent_of_inference(self):
        self.exercise_held(startup=True)

    def test_active_expiry_rejects_late_inference_and_heartbeat(self):
        self.exercise_held()


if __name__ == "__main__":
    unittest.main()
