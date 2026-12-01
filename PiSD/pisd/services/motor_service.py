from __future__ import annotations

import atexit
from functools import wraps
import secrets
import threading
import time
from dataclasses import dataclass
from typing import Any, Callable

from pisd.core.errors import ErrorReport, ErrorReporter, PiSDErrorCodes
from pisd.core.value_utils import clamp_float, clamp_int, normalize_direction

try:  # PiServer uses the same RPi.GPIO style path. rpi-lgpio can provide compatibility on newer OS installs.
    import RPi.GPIO as GPIO  # type: ignore

    GPIO_AVAILABLE = True
except Exception:  # pragma: no cover
    GPIO = None  # type: ignore
    GPIO_AVAILABLE = False


def normalize_test_direction(value: Any, default: int = 1) -> int:
    """Accept user-facing motor test directions and convert to +1/-1.

    Direction 1 means the driver's first/forward pin is active. Direction 2
    means the driver's second/reverse pin is active. These are deliberately
    raw channel directions so each physical car can be calibrated.
    """
    if isinstance(value, str):
        text = value.strip().lower().replace("-", "_").replace(" ", "_")
        if text in {"1", "+1", "direction_1", "direction1", "dir_1", "dir1", "forward", "fwd", "pin1", "a"}:
            return 1
        if text in {"2", "_1", "-1", "direction_2", "direction2", "dir_2", "dir2", "reverse", "rev", "backward", "pin2", "b"}:
            return -1
    return normalize_direction(value, default)


def motor_side_name(value: Any) -> str:
    """Normalize a motor-side name for calibration commands."""
    side = str(value or "").strip().lower()
    if side in {"l", "left"}:
        return "left"
    if side in {"r", "right"}:
        return "right"
    return side


@dataclass
class MotorConfig:
    left_pins: tuple[int, int] = (17, 27)
    right_pins: tuple[int, int] = (22, 23)
    pwm_frequency_hz: int = 1000
    left_direction: int = 1
    right_direction: int = 1
    steering_direction: int = 1
    left_max_speed: float = 1.0
    right_max_speed: float = 1.0
    left_bias: float = 0.0
    right_bias: float = 0.0
    steer_mix: float = 1.0
    steering_mode: str = "turn_rate"
    min_inside_speed: float = 0.0
    allow_pivot_turn: bool = False

    def apply(self, data: dict[str, Any] | None) -> None:
        if not isinstance(data, dict):
            return
        if "left_pins" in data and isinstance(data["left_pins"], (list, tuple)) and len(data["left_pins"]) == 2:
            self.left_pins = (
                clamp_int(data["left_pins"][0], 0, 27, self.left_pins[0]),
                clamp_int(data["left_pins"][1], 0, 27, self.left_pins[1]),
            )
        if "right_pins" in data and isinstance(data["right_pins"], (list, tuple)) and len(data["right_pins"]) == 2:
            self.right_pins = (
                clamp_int(data["right_pins"][0], 0, 27, self.right_pins[0]),
                clamp_int(data["right_pins"][1], 0, 27, self.right_pins[1]),
            )
        self.pwm_frequency_hz = clamp_int(data.get("pwm_frequency_hz", self.pwm_frequency_hz), 50, 5000, self.pwm_frequency_hz)
        self.left_direction = normalize_direction(data.get("left_direction", self.left_direction), self.left_direction)
        self.right_direction = normalize_direction(data.get("right_direction", self.right_direction), self.right_direction)
        self.steering_direction = normalize_direction(data.get("steering_direction", self.steering_direction), self.steering_direction)
        self.left_max_speed = clamp_float(data.get("left_max_speed", self.left_max_speed), 0.0, 1.0, self.left_max_speed)
        self.right_max_speed = clamp_float(data.get("right_max_speed", self.right_max_speed), 0.0, 1.0, self.right_max_speed)
        self.left_bias = clamp_float(data.get("left_bias", self.left_bias), -0.35, 0.35, self.left_bias)
        self.right_bias = clamp_float(data.get("right_bias", self.right_bias), -0.35, 0.35, self.right_bias)
        self.steer_mix = clamp_float(data.get("steer_mix", self.steer_mix), 0.0, 1.0, self.steer_mix)
        steering_mode = str(data.get("steering_mode", self.steering_mode) or self.steering_mode).strip().lower()
        self.steering_mode = steering_mode if steering_mode in {"turn_rate", "arcade_mix"} else self.steering_mode
        # PiSD_0_8_2: legacy turn_gain and turn_curve values are intentionally ignored.
        # Steering X now maps linearly to turn tightness: |x| = inside-wheel slowdown.
        self.min_inside_speed = clamp_float(data.get("min_inside_speed", self.min_inside_speed), 0.0, 0.95, self.min_inside_speed)
        raw_pivot = data.get("allow_pivot_turn", self.allow_pivot_turn)
        if isinstance(raw_pivot, str):
            self.allow_pivot_turn = raw_pivot.strip().lower() in {"true", "1", "yes", "on"}
        else:
            self.allow_pivot_turn = bool(raw_pivot)

    def as_dict(self) -> dict[str, Any]:
        return {
            "left_pins": list(self.left_pins),
            "right_pins": list(self.right_pins),
            "pwm_frequency_hz": int(self.pwm_frequency_hz),
            "left_direction": int(self.left_direction),
            "right_direction": int(self.right_direction),
            "steering_direction": int(self.steering_direction),
            "left_max_speed": float(self.left_max_speed),
            "right_max_speed": float(self.right_max_speed),
            "left_bias": float(self.left_bias),
            "right_bias": float(self.right_bias),
            "steer_mix": float(self.steer_mix),
            "steering_mode": str(self.steering_mode),
            "min_inside_speed": float(self.min_inside_speed),
            "allow_pivot_turn": bool(self.allow_pivot_turn),
        }


class _MotorDriver:
    def __init__(
        self,
        pin_forward: int,
        pin_reverse: int,
        pwm_frequency_hz: int,
        hardware_enabled: bool,
        reporter: ErrorReporter,
        side: str,
    ):
        self.pin_forward = int(pin_forward)
        self.pin_reverse = int(pin_reverse)
        self.pwm_forward = None
        self.pwm_reverse = None
        self.side = side
        self.reporter = reporter
        self.setup_failed = False
        self.hardware_enabled = bool(hardware_enabled and GPIO_AVAILABLE)
        if self.hardware_enabled:
            try:
                GPIO.setup(self.pin_forward, GPIO.OUT)
                GPIO.setup(self.pin_reverse, GPIO.OUT)
                self.pwm_forward = GPIO.PWM(self.pin_forward, int(pwm_frequency_hz))
                self.pwm_reverse = GPIO.PWM(self.pin_reverse, int(pwm_frequency_hz))
                self.pwm_forward.start(0.0)
                self.pwm_reverse.start(0.0)
            except Exception as exc:
                # Keep partial PWM handles so cleanup can attempt both pins.
                # Never advertise a failed physical setup as successful simulated output.
                self.setup_failed = True
                self.hardware_enabled = False
                self.close()
                self.reporter.report(
                    PiSDErrorCodes.MOTOR_GPIO_SETUP_FAILED,
                    f"Failed to set up {side} motor GPIO/PWM; output disabled: {exc}",
                    context={"side": side, "forward_pin": self.pin_forward, "reverse_pin": self.pin_reverse},
                    exc=exc,
                )

    def set_speed(self, speed: float) -> bool:
        speed = clamp_float(speed, -1.0, 1.0, 0.0)
        if self.setup_failed:
            return False
        if not self.hardware_enabled:
            return True
        try:
            if speed > 0:
                self.pwm_forward.ChangeDutyCycle(speed * 100.0)
                self.pwm_reverse.ChangeDutyCycle(0.0)
            elif speed < 0:
                self.pwm_forward.ChangeDutyCycle(0.0)
                self.pwm_reverse.ChangeDutyCycle(-speed * 100.0)
            else:
                self.pwm_forward.ChangeDutyCycle(0.0)
                self.pwm_reverse.ChangeDutyCycle(0.0)
            return True
        except Exception as exc:
            self.reporter.report(
                PiSDErrorCodes.MOTOR_OUTPUT_FAILED,
                f"Failed to update {self.side} motor output: {exc}",
                context={"side": self.side, "speed": speed},
                exc=exc,
            )
            return False

    def stop(self) -> bool:
        if not self.hardware_enabled and not self.setup_failed:
            return True
        # A failed forward-pin write must not suppress the reverse-pin STOP.
        confirmed = not self.setup_failed
        for pwm in (self.pwm_forward, self.pwm_reverse):
            if pwm is None:
                confirmed = False
                continue
            try:
                pwm.ChangeDutyCycle(0.0)
            except Exception as exc:
                confirmed = False
                self.reporter.report(
                    PiSDErrorCodes.MOTOR_STOP_FAILED,
                    f"Failed to neutralize {self.side} motor PWM: {exc}",
                    context={"side": self.side}, exc=exc,
                )
        return confirmed

    def close(self) -> bool:
        confirmed = self.stop()
        for pwm in (self.pwm_forward, self.pwm_reverse):
            try:
                if pwm is not None:
                    pwm.stop()
            except Exception as exc:
                confirmed = False
                self.reporter.report(
                    PiSDErrorCodes.MOTOR_CLOSE_FAILED,
                    f"Failed to stop PWM on {self.side} motor: {exc}",
                    context={"side": self.side},
                    exc=exc,
                )
        return confirmed


class StaleOutputGeneration(RuntimeError):
    """A superseded operation may not touch motor output."""


def _track_qualification_timed_operation(method):
    @wraps(method)
    def tracked(self, *args, **kwargs):
        if self._qualification_session is None:
            return method(self, *args, **kwargs)
        with self._lock:
            self._qualification_timed_operations += 1
        try:
            return method(self, *args, **kwargs)
        finally:
            with self._lock:
                self._qualification_timed_operations -= 1
    return tracked


class MotorService:
    """Differential-drive motor service with real GPIO and simulation paths.

    All GPIO/PWM failures are captured with PiSD error codes and exposed in the
    service status. Real motor movement still requires explicit hardware mode.
    """

    def __init__(
        self,
        config: dict[str, Any] | None = None,
        hardware_enabled: bool = False,
        output_sink: Callable[[dict[str, Any]], None] | None = None,
        *, qualify_actuator_recovery: bool = False, qualify_ai_watchdog: bool = False,
    ):
        if type(qualify_actuator_recovery) is not bool or (qualify_actuator_recovery and hardware_enabled):
            raise ValueError("Actuator recovery qualification is hardware-disabled only.")
        if type(qualify_ai_watchdog) is not bool or (qualify_ai_watchdog and not qualify_actuator_recovery):
            raise ValueError("AI watchdog qualification requires isolated D01 authority.")
        self._qualification_watchdog_required = qualify_ai_watchdog
        self.config = MotorConfig()
        self.config.apply(config or {})
        self.requested_hardware = bool(hardware_enabled)
        self.hardware_enabled = bool(hardware_enabled and GPIO_AVAILABLE)
        if output_sink is not None and self.hardware_enabled:
            raise ValueError("PiSD Emulator motor output cannot be used with hardware enabled.")
        self.output_sink = output_sink
        self.last_left = 0.0
        self.last_right = 0.0
        # Logical/intended output is the vehicle-motion value before hardware direction
        # multipliers are applied. It should read positive on both sides for forward
        # travel even when a saved left/right_direction flips one physical motor.
        self.last_intended_left = 0.0
        self.last_intended_right = 0.0
        self.last_command: dict[str, Any] = {}
        self.last_error = ""
        self.last_error_code = PiSDErrorCodes.OK
        self.errors = ErrorReporter("motor")
        self._lock = threading.RLock()
        self._lease_condition = threading.Condition(self._lock)
        self.manual_command_timeout_s = 0.85
        self._manual_lease_id = None
        self._manual_lease_deadline = None
        self._manual_command_timed_out = False
        self._lease_thread = None
        self._lease_closed = False
        # D01 qualification remains simulation-only; lifecycle faults are never
        # cleared by a successful STOP or the scoped motion-fault recovery.
        self._actuator_fault_latched = False
        self._actuator_lifecycle_fault = False
        self._neutral_unconfirmed = False
        self._output_confirmed = True
        self._fault_generation = 0
        self._output_generation = 0
        self._qualification_session = secrets.token_hex(16) if qualify_actuator_recovery else None
        self._qualification_claim = None
        self._qualification_ai_generation = None
        self._qualification_ai_watchdog_key = None
        self._qualification_request = threading.local()
        self._qualification_timed_operations = 0
        self._last_sim_log_at = 0.0
        if hardware_enabled and not GPIO_AVAILABLE:
            self._record(
                PiSDErrorCodes.MOTOR_GPIO_MISSING,
                "RPi.GPIO is not available; motor service is in simulation mode.",
                severity="warning",
            )
        if self.hardware_enabled:
            try:
                GPIO.setmode(GPIO.BCM)
                GPIO.setwarnings(False)
            except Exception as exc:
                self.hardware_enabled = False
                self._record(
                    PiSDErrorCodes.MOTOR_GPIO_SETUP_FAILED,
                    f"Failed to initialise GPIO; motor service is in simulation mode: {exc}",
                    exc=exc,
                )
        self.left = _MotorDriver(*self.config.left_pins, self.config.pwm_frequency_hz, self.hardware_enabled, self.errors, "left")
        self.right = _MotorDriver(*self.config.right_pins, self.config.pwm_frequency_hz, self.hardware_enabled, self.errors, "right")
        if self.hardware_enabled and not (self.left.hardware_enabled and self.right.hardware_enabled):
            # A partial physical initialization is not the no-GPIO simulation
            # fallback: the other channel may still have active PWM handles.
            with self._lock:
                self._actuator_fault_latched = True
                self._actuator_lifecycle_fault = True
                self._fault_generation += 1
                self._stop_locked()
                for driver in (self.left, self.right):
                    self._close_driver_locked(driver)
                self._output_confirmed = False
                self._neutral_unconfirmed = True
                self.last_command["adapter_output_confirmed"] = False
            self.hardware_enabled = False
            self._record(
                PiSDErrorCodes.MOTOR_GPIO_SETUP_FAILED,
                "One or more motor drivers failed to initialise; physical output inhibited.",
            )
        atexit.register(self.close)

    def _record(
        self,
        code: str,
        message: str,
        *,
        severity: str = "error",
        context: dict[str, Any] | None = None,
        exc: BaseException | None = None,
    ) -> ErrorReport:
        report = self.errors.report(code, message, severity=severity, context=context, exc=exc)
        self.last_error = report.message
        self.last_error_code = report.code
        return report

    def get_config(self) -> dict[str, Any]:
        with self._lock:
            data = self.config.as_dict()
            data.update(
                {
                    "hardware_requested": bool(self.requested_hardware),
                    "hardware_enabled": bool(self.hardware_enabled),
                    "gpio_available": bool(GPIO_AVAILABLE),
                    "adapter": "rpigpio" if self.hardware_enabled else ("emulator" if self.output_sink is not None else "simulation"),
                    "last_left": float(self.last_left),
                    "last_right": float(self.last_right),
                    "last_intended_left": float(self.last_intended_left),
                    "last_intended_right": float(self.last_intended_right),
                    "last_hardware_left": float(self.last_left),
                    "last_hardware_right": float(self.last_right),
                    "last_command": dict(self.last_command),
                    "manual_command_timeout_s": self.manual_command_timeout_s,
                    "manual_command_timed_out": self._manual_command_timed_out,
                    "manual_lease_active": self._manual_lease_deadline is not None,
                    "actuator_fault_latched": self._actuator_fault_latched,
                    "actuator_lifecycle_fault": self._actuator_lifecycle_fault,
                    "neutral_unconfirmed": self._neutral_unconfirmed,
                    "actuator_fault_generation": self._fault_generation,
                    "output_generation": self._output_generation,
                    "adapter_output_confirmed": self._output_confirmed,
                    "adapter_accepted_output": {"left": self.last_left, "right": self.last_right} if self._output_confirmed else None,
                    "physical_readback": None,
                    "last_error": str(self.last_error),
                    "last_error_code": str(self.last_error_code),
                }
            )
            if self._qualification_session is not None:
                data["actuator_recovery_session"] = self._qualification_session
                data["qualification_timed_operations"] = self._qualification_timed_operations
            data.update(self.errors.status_fields(limit=5))
            return data

    def status(self) -> dict[str, Any]:
        return self.get_config()

    def output_generation(self) -> int:
        with self._lock:
            return self._output_generation

    def stop_if_generation(self, generation: int) -> bool | None:
        """None means another command/STOP owns output; never stop its output."""
        with self._lock:
            if generation != self._output_generation:
                return None
            return self._stop_locked()

    def neutralize_ai_generation(self, generation):
        """Ordinary V17 held-throttle release: neutralize only the owned generation.

        Return the successor generation atomically; never grant isolated D01/D02
        authority or neutralize a newer owner. None means superseded, not STOP failure.
        """
        with self._lock:
            if self._qualification_session is not None or type(generation) is not int or generation != self._output_generation:
                return None, None
            confirmed = self._stop_locked()
            return confirmed, self._output_generation if confirmed else None

    def _qualification_grant(self, token):
        with self._lock:
            if (self._qualification_session is None or self.output_inhibited()
                    or self._qualification_timed_operations or not self._output_confirmed
                    or self._manual_lease_deadline is not None
                    or any(v != 0.0 for v in (self.last_left, self.last_right,
                                              self.last_intended_left, self.last_intended_right))):
                return False
            self._qualification_claim = token
            self._qualification_ai_generation = None
            self._qualification_ai_watchdog_key = None
            return True

    def _qualification_revoke(self):
        with self._lock:
            self._qualification_claim = None
            self._qualification_ai_generation = None
            self._qualification_ai_watchdog_key = None
            self._clear_manual_lease_locked()

    def _qualification_enter(self, token):
        self._qualification_request.token = token

    def _qualification_leave(self):
        self._qualification_request.token = None

    def _qualification_begin_ai(self, *, watchdog_key=None):
        with self._lock:
            if (self._qualification_claim is None
                    or getattr(self._qualification_request, "token", None) != self._qualification_claim
                    or self.output_inhibited()):
                raise StaleOutputGeneration("Fresh scoped AI start authority required.")
            if self._qualification_watchdog_required and watchdog_key is None:
                raise StaleOutputGeneration("D02 AI start requires a watchdog session.")
            self._qualification_ai_watchdog_key = watchdog_key
            self._qualification_ai_generation = self._output_generation
            return self._output_generation

    def _qualification_watchdog_stop(self, generation, key):
        with self._lock:
            if (generation != self._output_generation or key is None
                    or key is not self._qualification_ai_watchdog_key):
                return None
            self._qualification_claim = None
            return self._stop_locked()

    def _qualification_release_ai(self, generation, key):
        """Isolated D02 successor: preserve the current session only at confirmed zero.

        No new claim, deadline renewal or physical authority is issued.
        The caller's watchdog retains the original AI progress deadline.
        """
        with self._lock:
            if (self.requested_hardware or self.hardware_enabled
                    or self._qualification_session is None
                    or not self._qualification_watchdog_required
                    or self._qualification_claim is None
                    or self._qualification_ai_generation != generation
                    or self._output_generation != generation
                    or key is None or key is not self._qualification_ai_watchdog_key
                    or self.output_inhibited()):
                return None, None
            claim = self._qualification_claim
            if self._stop_locked() is not True:
                self._qualification_claim = None
                return False, None
            if self._qualification_claim != claim or self.output_inhibited():
                return None, None
            self._qualification_ai_generation = self._output_generation
            self._qualification_ai_watchdog_key = key
            return True, self._output_generation

    def commit_ai_generation(self, generation: int, *, steering: float, throttle: float, watchdog_key=None):
        """Check ownership and commit under the same motor lock."""
        with self._lock:
            if generation != self._output_generation:
                raise StaleOutputGeneration("AI output generation superseded.")
            qualified = self._qualification_session is not None
            if qualified and (self._qualification_claim is None or self._qualification_ai_generation != generation):
                raise StaleOutputGeneration("AI generation has no scoped driving authority.")
            if self._qualification_watchdog_required and (watchdog_key is None or watchdog_key is not self._qualification_ai_watchdog_key):
                raise StaleOutputGeneration("D02 AI commit requires its registered watchdog session.")
            if qualified:
                self._qualification_request.ai_commit = True
            try:
                left, right = self.update(steering=steering, throttle=throttle, control_source="ai")
                if qualified:
                    self._qualification_ai_generation = self._output_generation
                return left, right, self._output_generation, self.status()
            finally:
                if qualified:
                    self._qualification_request.ai_commit = False

    def output_inhibited(self) -> bool:
        with self._lock:
            return self._actuator_fault_latched or self._neutral_unconfirmed or self._lease_closed

    def _recover_simulated_motion_fault(self, *, fault_generation, output_generation, recovery_session=None):
        """Internal D01 qualification entry; caller holds authority and AI guards.

        Never enable hardware, repair a lifecycle failure, or authorize motion.
        A checked prior neutral and a new successful STOP are both mandatory.
        """
        with self._lock:
            if (self.requested_hardware or self.hardware_enabled or self._lease_closed
                    or self._qualification_session is None):
                return False, "Recovery qualification requires an open hardware-disabled opt-in adapter."
            if recovery_session != self._qualification_session:
                return False, "Recovery request belongs to a different qualification session."
            if self._qualification_claim is not None or self._qualification_timed_operations:
                return False, "Release authority and finish timed operations before recovery."
            if self._actuator_lifecycle_fault:
                return False, "Driver lifecycle fault requires separate resolution."
            if not self._actuator_fault_latched:
                return False, "No motion fault is latched."
            if (type(fault_generation) is not int or fault_generation != self._fault_generation
                    or type(output_generation) is not int or output_generation != self._output_generation):
                return False, "Recovery request is stale; inspect current fault and output generations."
            if (self._manual_lease_deadline is not None or self._neutral_unconfirmed
                    or self._output_confirmed is not True
                    or any(value != 0.0 for value in (self.last_left, self.last_right,
                                                       self.last_intended_left, self.last_intended_right))):
                return False, "Explicit STOP and confirmed idle neutral are required."
            if not self._stop_locked():
                return False, "Neutral could not be reconfirmed; actuator remains inhibited."
            self._actuator_fault_latched = False
            self._fault_generation += 1
            return True, "Actuator fault cleared at neutral; fresh driving authority required."

    @_track_qualification_timed_operation
    def run_timed_drive(
        self,
        *,
        steering: float = 0.0,
        throttle: float = 0.0,
        duration: float = 0.75,
        label: str = "motor_tuning_drive",
    ) -> dict[str, Any]:
        """Run a normal differential-drive command for a short timed tuning test.

        This uses the same ``update`` path as Manual Drive and AI Mode, so it
        respects steering_mode, linear X turn mapping, motor direction, bias,
        and max-speed settings. It always requests a stop in ``finally`` so a
        tuning run cannot leave the last command latched after the delay.
        """
        requested_steering = clamp_float(steering, -1.0, 1.0, 0.0)
        requested_throttle = clamp_float(throttle, -1.0, 1.0, 0.0)
        duration_s = clamp_float(duration, 0.05, 10.0, 0.75)
        label_text = str(label or "motor_tuning_drive").strip()[:80] or "motor_tuning_drive"

        left = right = 0.0
        left_intended = right_intended = 0.0
        started_at = time.time()
        generation = None
        try:
            with self._lock:
                left, right = self.update(steering=requested_steering, throttle=requested_throttle)
                generation = self._output_generation
                left_intended = self.last_intended_left
                right_intended = self.last_intended_right
                self.last_command.update({
                    "mode": "motor_tuning_timed_drive",
                    "label": label_text,
                    "duration": duration_s,
                    "started_at": started_at,
                })
            if not self.hardware_enabled:
                print(
                    f"[PiSD MOTOR TUNE SIM] label={label_text} steering={requested_steering:+.2f} "
                    f"throttle={requested_throttle:+.2f} hardware_left={left:+.2f} hardware_right={right:+.2f} "
                    f"intended_left={left_intended:+.2f} intended_right={right_intended:+.2f} duration={duration_s:.2f}s"
                )
            time.sleep(duration_s)
            ok = True
        finally:
            stopped = self.stop_if_generation(generation) if generation is not None else False
        ok = ok and stopped is True

        status = self.status()
        return {
            "ok": bool(ok),
            "code": PiSDErrorCodes.OK if ok else PiSDErrorCodes.MOTOR_STOP_FAILED,
            "message": ("Timed tuning drive completed and motors were stopped." if ok else
                        "Timed tuning drive superseded by newer output or STOP." if stopped is None else
                        "Timed tuning drive STOP not confirmed."),
            "label": label_text,
            "steering": requested_steering,
            "throttle": requested_throttle,
            "duration": duration_s,
            "left": left,
            "right": right,
            "left_intended": float(left_intended),
            "right_intended": float(right_intended),
            "left_hardware": left,
            "right_hardware": right,
            "hardware_output_enabled": bool(self.hardware_enabled),
            "motor": status,
        }

    @_track_qualification_timed_operation
    def test_motor_channel(
        self,
        side: str,
        *,
        direction: int | str = 1,
        speed: float = 0.2,
        duration: float = 0.35,
        apply_config_direction: bool = False,
    ) -> dict[str, Any]:
        """Run one motor, one direction, one speed, then stop.

        This is for hardware calibration. It bypasses differential steering mix
        so the user can identify each physical motor direction independently.
        Direction 1 drives the driver's first/forward pin. Direction 2 drives
        the driver's second/reverse pin. When ``apply_config_direction`` is
        true, the saved left/right direction multiplier is also applied.
        """
        side_name = motor_side_name(side)
        if side_name not in {"left", "right"}:
            report = self._record(
                PiSDErrorCodes.MOTOR_TEST_INVALID,
                "Motor channel test side must be 'left' or 'right'.",
                context={"side": side},
            )
            return {"ok": False, "code": report.code, "message": report.message, "error": report.as_dict(), "motor": self.status()}

        direction_value = normalize_test_direction(direction, 1)
        requested_speed = clamp_float(speed, 0.0, 1.0, 0.2)
        if requested_speed < 0.01:
            report = self._record(
                PiSDErrorCodes.MOTOR_TEST_INVALID,
                "Motor channel test speed must be at least 0.01.",
                context={"side": side_name, "speed": speed},
            )
            return {"ok": False, "code": report.code, "message": report.message, "error": report.as_dict(), "motor": self.status()}

        duration_s = clamp_float(duration, 0.05, 2.0, 0.35)
        config_direction = self.config.left_direction if side_name == "left" else self.config.right_direction
        effective_direction = direction_value * (config_direction if apply_config_direction else 1)
        effective_speed = clamp_float(requested_speed * effective_direction, -1.0, 1.0, 0.0)

        with self._lock:
            self._require_output_permission_locked(effective_speed, 0.0)
            if not self._stop_locked():
                raise RuntimeError("Motor channel test refused: neutral not confirmed.")
            self._output_generation += 1
            generation = self._output_generation
            driver = self.left if side_name == "left" else self.right
            if not self._adapter_call_locked(driver, "set_speed", effective_speed):
                self._motion_fault_locked("Motor channel test output not confirmed.", {"side": side_name, "speed": effective_speed})
            ok = True
            if side_name == "left":
                self.last_left = effective_speed
                self.last_right = 0.0
                self.last_intended_left = requested_speed * direction_value
                self.last_intended_right = 0.0
            else:
                self.last_left = 0.0
                self.last_right = effective_speed
                self.last_intended_left = 0.0
                self.last_intended_right = requested_speed * direction_value
            self.last_command = {
                "mode": "motor_channel_test",
                "side": side_name,
                "direction": direction_value,
                "direction_label": "direction_1" if direction_value > 0 else "direction_2",
                "speed": requested_speed,
                "effective_speed": effective_speed,
                "intended_speed": requested_speed * direction_value,
                "duration": duration_s,
                "apply_config_direction": bool(apply_config_direction),
                "left_intended": self.last_intended_left,
                "right_intended": self.last_intended_right,
                "left_hardware": self.last_left,
                "right_hardware": self.last_right,
                "timestamp": time.time(),
            }
            if not self._emit_virtual_output_locked():
                self.last_left = self.last_right = 0.0  # preceding STOP was confirmed
                self._motion_fault_locked("Motor channel virtual output not confirmed.", {"side": side_name})
            self._output_confirmed = True

        if not self.hardware_enabled:
            print(
                f"[PiSD MOTOR TEST SIM] side={side_name} direction={'direction_1' if direction_value > 0 else 'direction_2'} "
                f"speed={requested_speed:.2f} effective={effective_speed:+.2f} duration={duration_s:.2f}s"
            )

        try:
            time.sleep(duration_s)
        finally:
            stopped = self.stop_if_generation(generation)
            ok = stopped is True and ok

        status = self.status()
        return {
            "ok": bool(ok),
            "code": PiSDErrorCodes.OK if ok else PiSDErrorCodes.MOTOR_TEST_OUTPUT_FAILED,
            "message": ("Motor channel test completed and stopped." if ok else
                        "Motor channel test superseded by newer output or STOP." if stopped is None else
                        "Motor channel test STOP not confirmed."),
            "side": side_name,
            "direction": direction_value,
            "direction_label": "direction_1" if direction_value > 0 else "direction_2",
            "speed": requested_speed,
            "effective_speed": effective_speed,
            "duration": duration_s,
            "apply_config_direction": bool(apply_config_direction),
            "hardware_output_enabled": bool(self.hardware_enabled),
            "motor": status,
        }

    def apply_settings(self, data: dict[str, Any] | None) -> dict[str, Any]:
        with self._lock:
            pin_or_pwm_changed = False
            if isinstance(data, dict):
                old = self.config.as_dict()
                self.config.apply(data)
                new = self.config.as_dict()
                pin_or_pwm_changed = (
                    old["left_pins"] != new["left_pins"]
                    or old["right_pins"] != new["right_pins"]
                    or old["pwm_frequency_hz"] != new["pwm_frequency_hz"]
                )
            else:
                self._record(PiSDErrorCodes.MOTOR_CONFIG_INVALID, "Motor settings payload was not an object.")
            if not self._stop_locked():
                if isinstance(data, dict):
                    self.config.apply(old)
                raise RuntimeError("Motor settings refused: neutral not confirmed.")
            if pin_or_pwm_changed:
                try:
                    if self._actuator_fault_latched or self._lease_closed:
                        raise RuntimeError("Driver rebuild inhibited pending actuator recovery.")
                    self._rebuild_drivers_locked()
                except Exception:
                    self.config.apply(old)
                    raise
            return self.get_config()

    def _clear_manual_lease_locked(self):
        self._manual_lease_id = None
        self._manual_lease_deadline = None
        self._lease_condition.notify_all()

    def _expire_manual_lease_locked(self, now=None):
        now = time.monotonic() if now is None else now
        if self._manual_lease_deadline is None or now < self._manual_lease_deadline:
            return False
        self._stop_locked()
        self._manual_command_timed_out = True
        return True

    def _ensure_lease_worker_locked(self):
        if self._lease_thread is None:
            self._lease_thread = threading.Thread(target=self._manual_lease_loop,
                                                  daemon=True, name="PiSDManualLease")
            self._lease_thread.start()

    def _manual_lease_loop(self):
        with self._lease_condition:
            while not self._lease_closed:
                if self._manual_lease_deadline is None:
                    self._lease_condition.wait()
                    continue
                if self._expire_manual_lease_locked():
                    continue
                remaining = self._manual_lease_deadline - time.monotonic()
                self._lease_condition.wait(timeout=max(0.0, remaining))

    def update_manual(self, steering, throttle, *, control_source="manual"):
        """Return the applied output and its private, one-command renewal token."""
        with self._lock:
            left, right = self.update(steering, throttle, control_source=control_source)
            return left, right, self._manual_lease_id

    def renew_manual_lease(self, lease_id):
        """Renew only existing live output; never start or replay motor commands."""
        with self._lock:
            now = time.monotonic()
            self._expire_manual_lease_locked(now)
            if (not isinstance(lease_id, str) or not self._manual_lease_id
                    or self._manual_lease_deadline is None
                    or not secrets.compare_digest(lease_id, self._manual_lease_id)):
                return False
            self._manual_lease_deadline = now + self.manual_command_timeout_s
            self._lease_condition.notify_all()
            return True

    def update(self, steering: float = 0.0, throttle: float = 0.0, steer_mix: float | None = None, *, control_source: str = "other") -> tuple[float, float]:
        with self._lock:
            if self._lease_closed:
                raise RuntimeError("Motor service is closed.")
            if self._qualification_session is None:
                self._clear_manual_lease_locked()
                self._manual_command_timed_out = False
            steering = clamp_float(steering, -1.0, 1.0, 0.0)
            throttle = clamp_float(throttle, -1.0, 1.0, 0.0)
            mix = self.config.steer_mix if steer_mix is None else clamp_float(steer_mix, 0.0, 1.0, self.config.steer_mix)
            left, right, left_intended, right_intended = self._map_drive_locked(steering, throttle, mix)
            output_left = left
            output_right = right

            if (self._qualification_watchdog_required and control_source == "ai"
                    and (output_left != 0.0 or output_right != 0.0)
                    and not getattr(self._qualification_request, "ai_commit", False)):
                raise StaleOutputGeneration("D02 autonomous output requires a watchdog-mediated commit.")
            self._require_output_permission_locked(output_left, output_right)
            if self._qualification_session is not None:
                self._clear_manual_lease_locked()
                self._manual_command_timed_out = False
            self._output_generation += 1
            if self._neutral_unconfirmed and output_left == 0.0 and output_right == 0.0:
                if not self._stop_locked():
                    raise RuntimeError("Neutral output not confirmed.")
                return 0.0, 0.0
            previous_output = (self.last_left, self.last_right)
            # Do not energize the second channel after a known first-channel failure.
            if not self._adapter_call_locked(self.left, "set_speed", output_left):
                self._motion_fault_locked("Left motor output not confirmed.", {"left": output_left, "right": output_right})
            if not self._adapter_call_locked(self.right, "set_speed", output_right):
                self._motion_fault_locked("Right motor output not confirmed.", {"left": output_left, "right": output_right})
            self.last_left = output_left
            self.last_right = output_right
            self.last_intended_left = left_intended
            self.last_intended_right = right_intended
            self.last_command = {
                "steering": steering,
                "throttle": throttle,
                "control_source": control_source if control_source in {"manual", "manual_assist", "ai", "other"} else "other",
                "steer_mix": mix,
                "steering_mode": self.config.steering_mode,
                "min_inside_speed": self.config.min_inside_speed,
                "allow_pivot_turn": self.config.allow_pivot_turn,
                "left_intended": left_intended,
                "right_intended": right_intended,
                "left_hardware": output_left,
                "right_hardware": output_right,
                "left_hardware_target": left,
                "right_hardware_target": right,
                "timestamp": time.time(),
            }
            if not self._emit_virtual_output_locked():
                self.last_left, self.last_right = previous_output
                self._motion_fault_locked("Virtual output not confirmed.", {"left": output_left, "right": output_right})
            self._output_confirmed = True
            self._neutral_unconfirmed = False
            if control_source in {"manual", "manual_assist"} and (abs(left) > 1e-6 or abs(right) > 1e-6):
                self._manual_lease_id = secrets.token_hex(16)
                self._manual_lease_deadline = time.monotonic() + self.manual_command_timeout_s
                try:
                    self._ensure_lease_worker_locked()
                except Exception:
                    self._stop_locked()
                    raise
                self._lease_condition.notify_all()
        if not self.hardware_enabled:
            self._log_sim_command(steering, throttle, mix, output_left, output_right)
        return left, right

    def stop(self) -> bool:
        """Return the current adapter stop result, independent of error history."""
        with self._lock:
            if self._qualification_session is not None:
                self._qualification_claim = None
            return self._stop_locked()

    def close(self) -> None:
        with self._lock:
            if self._lease_closed:
                return
            self._lease_closed = True
            self._lease_condition.notify_all()
            try:
                self._stop_locked()
            except Exception as exc:
                self._record(PiSDErrorCodes.MOTOR_CLOSE_FAILED, f"Motor stop during close failed: {exc}", exc=exc)
            closed = [self._close_driver_locked(driver) for driver in (self.left, self.right)]
            if not all(closed):
                self._output_confirmed = False
                self._neutral_unconfirmed = True
                self._actuator_fault_latched = True
                self._fault_generation += 1
                self.last_command["adapter_output_confirmed"] = False
            if self.requested_hardware and GPIO_AVAILABLE:
                try:
                    GPIO.cleanup()
                except Exception as exc:
                    self._output_confirmed = False
                    self._neutral_unconfirmed = True
                    self._actuator_fault_latched = True
                    self._fault_generation += 1
                    self.last_command["adapter_output_confirmed"] = False
                    self._record(PiSDErrorCodes.MOTOR_CLOSE_FAILED, f"GPIO cleanup failed: {exc}", exc=exc)

    def _map_drive_locked(self, steering: float, throttle: float, steer_mix: float) -> tuple[float, float, float, float]:
        left_intended, right_intended = self._map_drive_intended_locked(steering, throttle, steer_mix)
        left_hardware = self._apply_hardware_direction(left_intended, self.config.left_direction)
        right_hardware = self._apply_hardware_direction(right_intended, self.config.right_direction)
        return left_hardware, right_hardware, left_intended, right_intended

    def _map_drive_intended_locked(self, steering: float, throttle: float, steer_mix: float) -> tuple[float, float]:
        steering *= -1.0 if self.config.steering_direction < 0 else 1.0
        if self.config.steering_mode == "arcade_mix":
            left = throttle - steer_mix * steering
            right = throttle + steer_mix * steering
        else:
            left, right = self._map_turn_rate_locked(steering, throttle)
        left = self._apply_logical_tuning(left, self.config.left_max_speed, self.config.left_bias)
        right = self._apply_logical_tuning(right, self.config.right_max_speed, self.config.right_bias)
        return left, right

    def _map_turn_rate_locked(self, steering: float, throttle: float) -> tuple[float, float]:
        """Map speed + curvature intent to differential output.

        In turn-rate mode, throttle controls travel speed along the selected
        curve and steering controls curve tightness. Positive steering means a
        right curve; negative steering means a left curve. The default mapping
        slows the inside wheel rather than reversing it, so full steering gives
        the tightest non-pivot curve instead of immediately spinning in place.
        """
        speed = clamp_float(throttle, -1.0, 1.0, 0.0)
        steer = clamp_float(steering, -1.0, 1.0, 0.0)
        # PiSD_0_8_2: real motor steering is linear.
        # Full steering (|steer| == 1) reaches the configured tightest non-pivot
        # turn. Half steering (|steer| == 0.5) slows the inside wheel by half.
        turn_mag = clamp_float(abs(steer), 0.0, 1.0, 0.0)
        if turn_mag <= 1e-6:
            return speed, speed

        if self.config.allow_pivot_turn and abs(speed) < 1e-4:
            pivot = turn_mag
            return (pivot, -pivot) if steer > 0 else (-pivot, pivot)

        if self.config.allow_pivot_turn:
            inside_factor = 1.0 - (2.0 * turn_mag)
        else:
            inside_factor = max(clamp_float(self.config.min_inside_speed, 0.0, 0.95, 0.0), 1.0 - turn_mag)

        if steer > 0:
            # Right curve: left/outside wheel keeps requested speed, right/inside wheel slows.
            return speed, speed * inside_factor
        # Left curve: right/outside wheel keeps requested speed, left/inside wheel slows.
        return speed * inside_factor, speed

    def _apply_logical_tuning(self, value: float, max_speed: float, bias: float) -> float:
        value = clamp_float(value, -1.0, 1.0, 0.0)
        if abs(value) > 1e-4 and abs(bias) > 1e-4:
            value += (1.0 if value > 0 else -1.0) * bias
        value = clamp_float(value, -1.0, 1.0, 0.0)
        value *= clamp_float(max_speed, 0.0, 1.0, 1.0)
        return clamp_float(value, -1.0, 1.0, 0.0)

    def _apply_hardware_direction(self, value: float, direction: int) -> float:
        value = clamp_float(value, -1.0, 1.0, 0.0)
        value *= -1.0 if direction < 0 else 1.0
        return clamp_float(value, -1.0, 1.0, 0.0)

    def _require_output_permission_locked(self, left, right):
        if left == 0.0 and right == 0.0:
            return
        if self._actuator_fault_latched or self._neutral_unconfirmed or self._lease_closed:
            raise RuntimeError("Actuator output inhibited; explicit qualified recovery required.")
        if self._qualification_session is not None:
            scoped = (self._qualification_claim is not None and
                      getattr(self._qualification_request, "token", None) == self._qualification_claim)
            ai_scoped = (self._qualification_claim is not None and
                         getattr(self._qualification_request, "ai_commit", False) and
                         self._qualification_ai_generation == self._output_generation)
            if not (scoped or ai_scoped):
                raise StaleOutputGeneration("Nonzero output requires fresh scoped qualification authority.")

    def _adapter_call_locked(self, driver, method, *args):
        try:
            return getattr(driver, method)(*args) is True
        except Exception as exc:
            self._record(PiSDErrorCodes.MOTOR_OUTPUT_FAILED, f"Motor adapter {method} raised: {exc}", exc=exc)
            return False

    def _motion_fault_locked(self, message, context):
        self._actuator_fault_latched = True
        self._qualification_claim = None
        self._output_confirmed = False
        self._fault_generation += 1
        self._clear_manual_lease_locked()
        stopped = self._stop_locked()
        self._record(PiSDErrorCodes.MOTOR_OUTPUT_FAILED, message,
                     context={**context, "neutral_confirmed": stopped, "fault_generation": self._fault_generation})
        raise RuntimeError(message + " Both channel STOPs attempted; actuator inhibited.")

    def _stop_locked(self) -> bool:
        self._qualification_ai_generation = None
        self._qualification_ai_watchdog_key = None
        self._output_generation += 1
        self._clear_manual_lease_locked()
        previous_left, previous_right = self.last_left, self.last_right
        self.last_left = 0.0
        self.last_right = 0.0
        self.last_intended_left = 0.0
        self.last_intended_right = 0.0
        self.last_command = {
            "steering": 0.0,
            "throttle": 0.0,
            "control_source": "stopped",
            "steer_mix": self.config.steer_mix,
            "steering_mode": self.config.steering_mode,
            "min_inside_speed": self.config.min_inside_speed,
            "allow_pivot_turn": self.config.allow_pivot_turn,
            "left_intended": 0.0,
            "right_intended": 0.0,
            "left_hardware": 0.0,
            "right_hardware": 0.0,
            "timestamp": time.time(),
        }
        left_ok = self._adapter_call_locked(self.left, "stop")
        right_ok = self._adapter_call_locked(self.right, "stop")
        sink_ok = self._emit_virtual_output_locked()
        confirmed = left_ok and right_ok and sink_ok
        self._output_confirmed = confirmed
        self._neutral_unconfirmed = not confirmed
        if not confirmed:
            self._fault_generation += 1
            # Legacy numeric fields are last known values, not readback. The
            # explicit accepted-output field is null while outcome is unknown.
            self.last_left, self.last_right = previous_left, previous_right
            self.last_command["adapter_output_confirmed"] = False
            self.last_command["left_hardware"] = previous_left
            self.last_command["right_hardware"] = previous_right
            self._record(
                PiSDErrorCodes.MOTOR_STOP_FAILED,
                "Motor stop command failed on one or more channels.",
                context={"left_ok": left_ok, "right_ok": right_ok, "sink_ok": sink_ok},
            )
        return confirmed

    def _emit_virtual_output_locked(self) -> bool:
        if self.output_sink is None:
            return True
        payload = {
            "left_hardware": float(self.last_left),
            "right_hardware": float(self.last_right),
            "left_intended": float(self.last_intended_left),
            "right_intended": float(self.last_intended_right),
            "config": self.config.as_dict(),
            "command": dict(self.last_command),
        }
        try:
            if self.output_sink(payload) is False:
                raise RuntimeError("Virtual output adapter refused command.")
            return True
        except Exception as exc:
            self._record(
                PiSDErrorCodes.MOTOR_OUTPUT_FAILED,
                f"Virtual motor output adapter failed: {exc}",
                context=payload,
                exc=exc,
            )
            return False

    def _rebuild_drivers_locked(self) -> None:
        # Always retire both old adapters before creating replacements.
        closed = [self._close_driver_locked(driver) for driver in (self.left, self.right)]
        if not all(closed):
            self._lifecycle_fault_locked("Old motor driver close not confirmed; rebuild refused.")
        try:
            self.left = _MotorDriver(*self.config.left_pins, self.config.pwm_frequency_hz, self.hardware_enabled, self.errors, "left")
            self.right = _MotorDriver(*self.config.right_pins, self.config.pwm_frequency_hz, self.hardware_enabled, self.errors, "right")
            if self.hardware_enabled and not (self.left.hardware_enabled and self.right.hardware_enabled):
                raise RuntimeError("Replacement motor driver initialization failed.")
            if not self._stop_locked():
                raise RuntimeError("Replacement neutral output not confirmed.")
        except Exception as exc:
            self._lifecycle_fault_locked(f"Motor driver rebuild failed: {exc}")

    def _close_driver_locked(self, driver):
        try:
            # Legacy virtual adapter close methods return None.
            return driver.close() is not False
        except Exception as exc:
            self._record(PiSDErrorCodes.MOTOR_CLOSE_FAILED, f"Motor close failed: {exc}", exc=exc)
            return False

    def _lifecycle_fault_locked(self, message):
        self._actuator_fault_latched = True
        self._actuator_lifecycle_fault = True
        self._qualification_claim = None
        self._fault_generation += 1
        self._stop_locked()
        # A successful subsequent STOP does not prove failed setup/close
        # completed. Keep the lifecycle failure explicit.
        self._output_confirmed = False
        self._neutral_unconfirmed = True
        self.last_command["adapter_output_confirmed"] = False
        self._record(PiSDErrorCodes.MOTOR_CLOSE_FAILED, message)
        raise RuntimeError(message)

    def _log_sim_command(self, steering: float, throttle: float, steer_mix: float, left: float, right: float) -> None:
        now = time.time()
        if now - self._last_sim_log_at >= 0.35:
            print(
                f"[PiSD MOTOR SIM] steering={steering:+.2f} throttle={throttle:+.2f} "
                f"mode={self.config.steering_mode} mix={steer_mix:.2f} "
                f"hardware_left={left:+.2f} hardware_right={right:+.2f} "
                f"intended_left={self.last_intended_left:+.2f} intended_right={self.last_intended_right:+.2f}"
            )
            self._last_sim_log_at = now
