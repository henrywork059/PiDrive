"""C03 hardware-disabled prototype tests; durations are test fixtures, not D02."""
import threading
import time
import unittest

from pisd.core.ai_progress_watchdog import ProvisionalAIProgressWatchdog, ProgressRejected
from pisd.services.motor_service import MotorService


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


if __name__ == "__main__":
    unittest.main()
