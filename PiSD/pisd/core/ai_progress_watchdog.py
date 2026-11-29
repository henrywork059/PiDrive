"""C03 independent watchdog for explicitly opted-in simulation qualification.

The caller supplies an explicit positive duration and hardware-disabled motor.
The D02 integration uses a fixed 200 ms budget; prototype fixtures may use
other durations. Production activation and physical guarantees are excluded.

One instance owns one provisional session. The condition uses the existing
motor RLock: expiry, generation check and motor commit share one boundary.
The watchdog worker never acquires the AI/fence lock or runs inference.
A blocked adapter/process/OS can still delay software neutralization.
"""
from __future__ import annotations

import threading
import time


class ProgressRejected(RuntimeError):
    """The test session cannot authorize this result."""


class ProvisionalAIProgressWatchdog:
    def __init__(self, motor, *, test_budget_ns: int, clock=time.monotonic_ns, qualification_key=None):
        if motor.requested_hardware or motor.hardware_enabled:
            raise ValueError("Provisional watchdog is restricted to hardware-disabled tests.")
        if type(test_budget_ns) is not int or test_budget_ns <= 0:
            raise ValueError("Explicit positive integer test budget required; D02 unapproved.")
        self._motor = motor
        self._qualification_key = qualification_key
        self._terminal_deadline = None
        self._clock = clock
        self._budget = test_budget_ns
        self._condition = threading.Condition(motor._lock)
        self._thread = None
        self._state = "inactive"
        self._generation = None
        self._deadline = None
        self._armed_at = None
        self._last_frame = 0
        self._last_fresh_ns = None
        self._neutral = None
        self._expired_at = None
        self._stop_finished_at = None

    def begin_test_session(self, *, worker=False):
        """One-shot isolated arm; no motor write and no production rearm."""
        with self._condition:
            if self._state != "inactive":
                raise ProgressRejected("Prototype session cannot be rearmed.")
            status = self._motor.status()
            if (self._motor.output_inhibited()
                    or status.get("adapter_output_confirmed") is not True
                    or status.get("adapter_accepted_output") != {"left": 0., "right": 0.}):
                raise ProgressRejected("Confirmed neutral and uninhibited test adapter required.")
            self._generation = self._motor.output_generation()
            self._armed_at = self._clock()
            self._deadline = self._armed_at + self._budget
            self._state = "armed"
            if worker:
                self._thread = threading.Thread(target=self._run, daemon=True,
                                                name="PiSDProvisionalAIWatchdog")
                try:
                    self._thread.start()
                except Exception:
                    self._finish_locked("worker_failed")
                    raise
            return self._generation

    def _finish_locked(self, reason):
        if self._state != "armed":
            return
        self._state = reason  # revoke before requesting neutral
        self._expired_at = self._clock() if reason == "expired" else None
        self._terminal_deadline = self._deadline
        self._deadline = None
        try:
            if self._qualification_key is not None:
                self._neutral = self._motor._qualification_watchdog_stop(self._generation, self._qualification_key)
            else:
                self._neutral = self._motor.stop_if_generation(self._generation)
        except Exception:
            self._neutral = False
        self._stop_finished_at = self._clock()
        self._condition.notify_all()

    def _check_locked(self):
        if self._state != "armed":
            return False
        if self._motor.output_generation() != self._generation:
            # A STOP or newer owner already superseded this session.
            # Never neutralize its command using a stale generation.
            self._state = "superseded"
            self._terminal_deadline = self._deadline
            self._deadline = None
            self._condition.notify_all()
            return False
        if self._motor.output_inhibited():
            self._finish_locked("inhibited")
            return False
        if self._clock() >= self._deadline:
            self._finish_locked("expired")
            return False
        return True

    def poll(self):
        """Deterministic test hook; worker performs the same check independently."""
        with self._condition:
            return self._check_locked()

    def _run(self):
        with self._condition:
            try:
                while self._check_locked():
                    remaining = self._deadline - self._clock()
                    self._condition.wait(timeout=max(0., remaining / 1_000_000_000))
            except Exception:
                self._finish_locked("worker_failed")

    def commit(self, *, generation, frame_seq, steering, throttle, reused,
               inference_started_ns=None, inference_finished_ns=None):
        """Guard the existing C02 commit; reused results cannot refresh expiry.

        Inputs are supplied by an isolated test harness, not external clients.
        Freshness depends on advancing frame identity and real inference
        completion, never on a heartbeat or mere camera availability.
        """
        with self._condition:
            if not self._check_locked():
                raise ProgressRejected("Test session no longer authorizes output.")
            if type(generation) is not int or generation != self._generation:
                raise ProgressRejected("Stale output generation.")
            if type(frame_seq) is not int or frame_seq <= 0 or type(reused) is not bool:
                raise ProgressRejected("Invalid frame identity or reused flag.")
            now = self._clock()
            if reused:
                if (self._last_fresh_ns is None or frame_seq != self._last_frame
                        or inference_started_ns is not None or inference_finished_ns is not None):
                    raise ProgressRejected("Reuse cannot authorize initial or changed-frame output.")
            elif (frame_seq <= self._last_frame
                  or type(inference_started_ns) is not int
                  or type(inference_finished_ns) is not int
                  or not self._armed_at <= inference_started_ns <= inference_finished_ns <= now
                  or (self._last_fresh_ns is not None and inference_finished_ns <= self._last_fresh_ns)):
                raise ProgressRejected("Fresh advancing inference required.")
            if not reused and now >= inference_finished_ns + self._budget:
                self._finish_locked("expired")
                raise ProgressRejected("Inference completion is too old to authorize motion.")
            old_deadline = self._deadline
            # A failed or superseded commit must not extend authorization.
            try:
                kwargs = {"watchdog_key": self._qualification_key} if self._qualification_key is not None else {}
                result = self._motor.commit_ai_generation(generation, steering=steering, throttle=throttle, **kwargs)
            except Exception:
                self._finish_locked("commit_failed")
                raise
            self._generation = result[2]
            if result[3].get("adapter_output_confirmed") is not True:
                self._finish_locked("commit_unconfirmed")
                raise ProgressRejected("Adapter output not confirmed.")
            # If an adapter call itself blocked across the deadline, neutralize
            # immediately on return; this cannot bound a blocked adapter call.
            now = self._clock()
            if now >= old_deadline or (not reused and now >= inference_finished_ns + self._budget):
                self._finish_locked("expired")
                raise ProgressRejected("Commit completed after authorization deadline.")
            if not reused:
                self._last_frame = frame_seq
                self._last_fresh_ns = inference_finished_ns
                self._deadline = inference_finished_ns + self._budget
            self._condition.notify_all()
            return result

    def status(self):
        with self._condition:
            return {"state": self._state, "generation": self._generation,
                    "deadline_ns": self._deadline, "last_fresh_frame": self._last_frame,
                    "terminal_deadline_ns": self._terminal_deadline, "armed_at_ns": self._armed_at,
                    "budget_ns": self._budget, "integrated_simulation_only": self._qualification_key is not None,
                    "last_fresh_ns": self._last_fresh_ns, "neutral_confirmed": self._neutral,
                    "expired_at_ns": self._expired_at, "stop_finished_at_ns": self._stop_finished_at,
                    "worker_alive": bool(self._thread and self._thread.is_alive()),
                    "prototype_only": True, "production_deadline_approved": False}

    def close(self):
        with self._condition:
            if self._state == "armed":
                self._finish_locked("closed")
            elif self._state == "inactive":
                self._state = "closed"
            thread = self._thread
            self._condition.notify_all()
        # Join outside the motor lock. There is no hard real-time guarantee
        # if the OS or adapter blocks; tests use a bounded fake/virtual adapter.
        if thread is not None and thread is not threading.current_thread():
            thread.join()
