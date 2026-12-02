"""Process-local V17 authority fence. Existing access control runs first.

The token is ephemeral, never a substitute for authorization. Legacy clients
remain supported when no V17 claim is active. STOP always remains accessible.
"""
from __future__ import annotations

import hmac
import secrets
import threading
import time
from contextlib import contextmanager

from pisd.core.value_utils import clamp_float


class AuthorityFence:
    def __init__(self, motor, ai, *, recording_transition=None, recovery_journal=None):
        self.motor, self.ai = motor, ai
        self.recording_transition = recording_transition
        self.recovery_journal = recovery_journal
        self.closing = False
        self.unified_ai_used = False
        self.unified_fault = ""
        self.lock = threading.RLock()
        self.token = None
        self.epoch = 0
        self.sequence = 0
        self.deadline = 0.0
        self.busy = 0
        self.timer = None
        self.manual_used = False
        self.neutral_unconfirmed = False
        self.ai_used = False
        # Only set after explicit isolated D01 recovery. Legacy clients cannot
        # distinguish delayed untagged motion from fresh post-fault intent.
        self.recovery_requires_claim = False
        self.qualification_mode = False

    def _observe_recovery_faults(self, motor=None, ai=None):
        # The durable open marker already covers process interruption. Never
        # perform storage operations inside STOP or watchdog expiry.
        if self.recovery_journal is None:
            return
        motor = self.motor.status() if motor is None else motor
        ai = self.ai.status() if ai is None else ai
        if (motor.get("actuator_fault_latched") is True
                or motor.get("neutral_unconfirmed") is True
                or ai.get("camera_frame_fault_latched") is True):
            self.recovery_journal.inhibit("Safety fault remains unresolved; explicit recovery required.")
        watchdog = ai.get("qualification_watchdog") or {}
        if self.ai_used and watchdog.get("state") not in (None, "armed"):
            self.recovery_journal.inhibit("AI progress authorization revoked; explicit recovery required.")

    def begin_shutdown(self):
        with self.lock:
            self.closing = True
            self._observe_recovery_faults()
            return self.revoke()

    def finish_shutdown(self, *, clean):
        with self.lock:
            if self.recovery_journal is None:
                return
            motor, ai = self.motor.status(), self.ai.status()
            self._observe_recovery_faults(motor, ai)
            confirmed = (self.closing and clean is True and not self.busy
                         and self.token is None and not self.neutral_unconfirmed
                         and motor.get("adapter_output_confirmed") is True
                         and motor.get("adapter_accepted_output") == {"left": 0., "right": 0.}
                         and motor.get("manual_lease_active") is False
                         and motor.get("actuator_fault_latched") is False
                         and motor.get("actuator_lifecycle_fault") is False
                         and ai.get("running") is False and ai.get("drive_output_enabled") is False
                         and ai.get("visual_prediction_active") is False
                         and not (ai.get("qualification_watchdog") or {}).get("worker_alive")
                         and not (self.ai._thread is not None and self.ai._thread.is_alive())
                         and (self.recording_transition is None or self.recording_transition.ready()))
            return self.recovery_journal.finish(clean=confirmed)

    def recovery_status(self):
        """Advisory snapshot for the isolated cockpit, never authorization.

        The recovery POST rechecks authority, worker, generations and neutral
        under the existing fence/AI/motor lock order.
        """
        with self.lock:
            motor = self.motor.status()
            ai = self.ai.status()
            self._observe_recovery_faults(motor, ai)
            journal_blocked = self.recovery_journal is not None and self.recovery_journal.blocked
            fault = motor.get("actuator_fault_latched") is True or journal_blocked
            reason = ""
            if self.closing:
                reason = "Runtime is shutting down."
            elif not self.qualification_mode:
                reason = "Recovery is restricted to isolated qualification."
            elif not fault:
                reason = "No actuator fault is latched."
            elif motor.get("actuator_lifecycle_fault") is not False:
                reason = "Driver lifecycle fault requires separate resolution."
            elif (self.token is not None or self.busy or self.neutral_unconfirmed
                  or motor.get("qualification_timed_operations") != 0
                  or ai.get("running") is not False or ai.get("drive_output_enabled") is not False
                  or ai.get("visual_prediction_active") is True
                  or ai.get("camera_frame_fault_latched") is not False):
                reason = "STOP, finish active operations and resolve camera faults first."
            elif (motor.get("adapter_output_confirmed") is not True
                  or motor.get("neutral_unconfirmed") is not False
                  or motor.get("manual_lease_active") is not False
                  or motor.get("adapter_accepted_output") != {"left": 0.0, "right": 0.0}
                  or any(motor.get(key) != 0.0 for key in ("last_intended_left", "last_intended_right", "last_left", "last_right"))):
                reason = "Confirmed neutral required; retry STOP."
            elif not motor.get("actuator_recovery_session"):
                reason = "Recovery session is unavailable."
            return {"isolated_only": True, "fault_latched": fault, "available": not reason,
                    "reason": reason, "journal_blocked": journal_blocked,
                    "journal_reason": self.recovery_journal.reason if journal_blocked else "",
                    "journal_session": self.recovery_journal.session if self.recovery_journal is not None else None,
                    "fault_generation": motor.get("actuator_fault_generation"),
                    "output_generation": motor.get("output_generation"),
                    "recovery_session": motor.get("actuator_recovery_session")}

    def _valid_token(self, token):
        return isinstance(token, str) and token.isascii() and len(token) == 64 and self.token is not None and hmac.compare_digest(token, self.token)

    def _invalidate(self):
        if self.qualification_mode:
            self.motor._qualification_revoke()
        self.epoch += 1
        self.token = None
        self.sequence = 0
        self.deadline = 0.0
        self.manual_used = False
        self.ai_used = False
        self.unified_ai_used = False
        if self.timer:
            self.timer.cancel()
            self.timer = None

    def _neutral(self):
        # Same lock order as admission: fence -> AI -> motor. Revoking AI
        # output precedes STOP so an in-flight prediction cannot restart it.
        self.neutral_unconfirmed = True
        try:
            ai = self.ai.keep_preview_for_manual_override(self.motor, stop_motors=False, reason="v17_authority_revoke")
        finally:
            stopped = self.motor.stop()
        self.neutral_unconfirmed = not bool(ai.get("ok") and stopped is True)
        return not self.neutral_unconfirmed

    def revoke(self, *, reason="", recovery_fault=False):
        with self.lock:
            finalize = self.unified_ai_used
            self._observe_recovery_faults()
            if recovery_fault and self.recovery_journal is not None:
                self.recovery_journal.inhibit(reason or "Driving fault; explicit recovery required.")
            self._invalidate()
            try:
                return self._neutral()
            finally:
                self._observe_recovery_faults()
                if self.neutral_unconfirmed and self.recovery_journal is not None:
                    self.recovery_journal.inhibit("Neutral output unconfirmed; explicit recovery required.")
                if finalize:
                    if reason:
                        self.unified_fault = reason
                    # Only mark pending and enqueue. No recorder lock, join or
                    # storage I/O under the motor-authority fence.
                    if self.recording_transition is not None:
                        self.recording_transition.request_stop()

    def _expire_if_needed(self):
        if self.token and (time.monotonic() >= self.deadline or self.motor.output_inhibited() or self.ai.safety_status()["latched"] or
                           (self.manual_used and self.motor.status()["manual_command_timed_out"]) or
                           (self.ai_used and (self.ai.safety_status()["state"] != "running" or
                                              self.ai.safety_status().get("watchdog_motion_revoked") is True)) or
                           (self.ai_used and getattr(self.ai, "manual_throttle_expired", lambda: False)())):
            reason = ("Driving authority expired; connection or command freshness lost."
                      if time.monotonic() >= self.deadline else
                      "AI driving stopped due to camera, inference, actuator or input fault.")
            self.revoke(reason=reason, recovery_fault=True)
            return True
        return False

    def _watch(self, epoch):
        with self.lock:
            if epoch != self.epoch or not self.token:
                return
            if self._expire_if_needed():
                return
            self.timer = threading.Timer(min(0.25, max(0.01, self.deadline-time.monotonic())), self._watch, args=(epoch,))
            self.timer.daemon = True
            self.timer.start()

    def claim(self, data, *, virtual_runtime=False):
        with self.lock:
            self._expire_if_needed()
            self._observe_recovery_faults()
            if self.closing or (self.recovery_journal is not None and self.recovery_journal.blocked):
                return {"ok": False, "message": "Explicit neutral recovery required before driving."}, 423
            virtual_ready = data.get("virtual_ready") is True
            if virtual_ready:
                if self.recovery_journal is not None:
                    return {"ok": False, "message": "Persistent qualification requires deliberate fresh authority; automatic readiness is disabled."}, 403
                # This is a separate, server-verified emulator-only path.
                # Never interpret automatic virtual readiness as physical consent.
                motor_state = self.motor.status()
                if (not virtual_runtime or motor_state.get("adapter") != "emulator"
                        or motor_state.get("hardware_enabled") is not False
                        or motor_state.get("hardware_requested") is not False):
                    return {"ok": False, "message": "Automatic readiness is emulator-only."}, 403
            elif data.get("safety_ack") is not True or data.get("enable_motor_output") is not True:
                return {"ok": False, "message": "Explicit motor acknowledgement required."}, 403
            if self.token or self.busy:
                return {"ok": False, "message": "Another operation owns driving authority."}, 409
            if self.neutral_unconfirmed:
                return {"ok": False, "message": "Previous neutral output unconfirmed; explicit STOP required."}, 503
            if self.ai.safety_status()["latched"]:
                return {"ok": False, "message": "Camera fault latched; explicit rearm required."}, 423
            if self.motor.output_inhibited():
                return {"ok": False, "message": "Actuator output inhibited; recovery pending."}, 503
            motor, ai = self.motor.status(), self.ai.status()
            if ai.get("qualification_watchdog") and ai["running"]:
                return {"ok":False,"message":"STOP and finish the previous D02 worker before claiming again."},409
            if ai["drive_output_enabled"] or motor["manual_lease_active"] or any(abs(motor[k]) > 1e-6 for k in ("last_left","last_right","last_intended_left","last_intended_right")):
                return {"ok": False, "message": "STOP and confirm neutral before claiming authority."}, 409
            # A claim starts with no residual additive input, including input
            # from a previously authorized classic preview session.
            self.ai.clear_manual_correction()
            if self.motor.stop() is not True:
                self.neutral_unconfirmed = True
                if self.recovery_journal is not None:
                    self.recovery_journal.inhibit("Neutral output not confirmed; explicit recovery required.")
                return {"ok": False, "message": "Motor adapter did not confirm neutral."}, 503
            self.epoch += 1
            self.token = secrets.token_hex(32)
            if self.qualification_mode and not self.motor._qualification_grant(self.token):
                self._invalidate()
                return {"ok": False, "message": "Scoped neutral authority not confirmed."}, 503
            self.sequence = 0
            self.manual_used = False
            self.deadline = time.monotonic() + self.motor.manual_command_timeout_s
            self._watch(self.epoch)
            return {"ok": True, "authority_token": self.token, "epoch": self.epoch,
                    "lease_timeout_s": self.motor.manual_command_timeout_s, "virtual_ready": virtual_ready}, 200

    def renew(self, token):
        with self.lock:
            self._expire_if_needed()
            if not self._valid_token(token):
                return False
            self.deadline = time.monotonic() + self.motor.manual_command_timeout_s
            return True

    def authorize(self, token, seq):
        # Caller holds lock. Consume sequence before executing the mutation.
        self._expire_if_needed()
        if not self._valid_token(token) or not isinstance(seq,str) or not seq.isascii() or not seq.isdecimal() or len(seq)>16:
            return False
        number = int(seq)
        if not self.sequence < number <= 9007199254740991:
            return False
        self.sequence = number
        return True

    @contextmanager
    def start_guard(self, ticket, *, unified=False, drive=False):
        # Expensive model preparation is outside the fence. Recheck the
        # admission epoch and sequence immediately before starting AI worker.
        with self.lock:
            self._expire_if_needed()
            epoch, sequence, token = ticket
            permitted = epoch == self.epoch and (
                (token is None and self.token is None) or
                (self._valid_token(token) and sequence == self.sequence))
            if self.closing or (drive and self.recovery_journal is not None and self.recovery_journal.blocked):
                permitted = False
            if drive and self.recording_transition is not None and not self.recording_transition.ready():
                permitted = False
            before = self.ai.status() if permitted and token is not None else {}
            yield permitted
            if permitted and token is not None:
                after = self.ai.status()
                # Recognize an actually started session even if its worker
                # failed before the start response was read back.
                started_unified = unified and after.get("unified_start_sequence") != before.get("unified_start_sequence")
                if after["drive_output_enabled"] or after.get("qualification_watchdog_sequence") != before.get("qualification_watchdog_sequence") or started_unified:
                    self.ai_used = True
                    if unified:
                        self.unified_ai_used = True
                        self.unified_fault = ""


def install_authority_fence(app, motor, ai, *, qualify_actuator_recovery=False, recording_transition=None, recovery_journal=None):
    from flask import g, jsonify, request

    if recovery_journal is not None and (qualify_actuator_recovery is not True or motor.requested_hardware or motor.hardware_enabled):
        raise ValueError("Persistent recovery is restricted to isolated virtual qualification.")
    fence = AuthorityFence(motor, ai, recording_transition=recording_transition, recovery_journal=recovery_journal)
    fence.qualification_mode = qualify_actuator_recovery is True
    fence.recovery_requires_claim = fence.qualification_mode
    app.config["pisd_authority_fence"] = fence
    protected = {"/api/control/manual", "/api/control/heartbeat", "/api/ai/start", "/api/ai/manual-correction",
                 "/api/motor/test-channel", "/api/motor/tune-run", "/api/motor/apply",
                 "/api/settings/apply", "/api/settings/reset", "/api/camera/apply", "/api/ai/config", "/api/ai/manual-throttle",
                 "/api/ai/load-model", "/api/ai/delete-model", "/api/safety/rearm",
                 "/api/safety/actuator-recover"}
    long_legacy = {"/api/motor/test-channel", "/api/motor/tune-run"}
    stop_paths = {"/api/control/stop", "/api/ai/stop", "/api/camera/stop", "/logout"}

    def denied(message, status=409):
        return jsonify(ok=False, message=message), status

    @app.post("/api/v17/authority/claim")
    def v17_authority_claim():
        data = request.get_json(silent=True)
        if not isinstance(data,dict):
            return denied("JSON object required.",400)
        result, status = fence.claim(data, virtual_runtime=(
            app.config.get("pisd_runtime_mode") == "emulator"
            and app.config.get("pisd_emulator") is not None))
        return jsonify(result), status

    @app.post("/api/safety/actuator-recover")
    def recover_actuator():
        if qualify_actuator_recovery is not True:
            return denied("Actuator recovery is restricted to isolated simulation qualification.", 403)
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return denied("JSON object required.", 400)
        if data.get("confirm") is not True:
            return denied("Explicit confirm=true required.", 403)
        # before_request holds the fence; retain fence -> AI -> motor order.
        if fence.closing or fence.token or fence.busy or fence.neutral_unconfirmed:
            return denied("STOP and release all active authority/operations before recovery.")
        with ai._lock:
            if (ai._running or ai._drive_output_enabled or
                    (ai._thread is not None and ai._thread.is_alive()) or
                    ai._visual_prediction_active or ai._camera_frame_fault_latched):
                return denied("Stop AI and resolve independent camera safety faults before recovery.")
            # Bind persistent recovery to the current process/session and
            # current neutral output; old request bodies cannot clear it.
            persistent = fence.recovery_journal
            if persistent is not None:
                state = fence.recovery_status()
                if (not state["available"] or data.get("journal_session") != persistent.session
                        or data.get("recovery_session") != state["recovery_session"]
                        or type(data.get("fault_generation")) is not int
                        or data["fault_generation"] != state["fault_generation"]
                        or type(data.get("output_generation")) is not int
                        or data["output_generation"] != state["output_generation"]):
                    return denied(state["reason"] or "Recovery session or generations changed; inspect again.")
            # An old ticket cannot become valid as a side effect of recovery.
            fence._invalidate()
            if persistent is not None and motor.status().get("actuator_fault_latched") is False:
                ok = motor.stop() is True
                message = "Neutral reconfirmed." if ok else "Neutral not confirmed."
            else:
                ok, message = motor._recover_simulated_motion_fault(
                    fault_generation=data.get("fault_generation"),
                    output_generation=data.get("output_generation"),
                    recovery_session=data.get("recovery_session"))
            if persistent is not None and ok:
                ok = persistent.recover()
                message = "Recovery confirmed; fresh driving authority required." if ok else persistent.reason
            if ok:
                ai.clear_manual_correction()
                ai._visual_prediction_epoch += 1
                fence.recovery_requires_claim = True
                fence.unified_fault = ""
            return jsonify(ok=ok, message=message, motor=motor.status(),
                           journal_blocked=persistent.blocked if persistent is not None else False,
                           fresh_authority_required=fence.recovery_requires_claim), 200 if ok else 409

    @app.post("/api/v17/authority/renew")
    def v17_authority_renew():
        if not fence.renew(request.headers.get("X-PiSD-Authority")):
            return denied("Authority expired or revoked; fresh acknowledgement required.")
        return jsonify(ok=True)

    @app.post("/api/v17/authority/release")
    def v17_authority_release():
        # An obsolete client may revoke only its own claim, not a new owner.
        with fence.lock:
            if not fence._valid_token(request.headers.get("X-PiSD-Authority")):
                return denied("Authority already expired or revoked.")
            confirmed = fence.revoke(reason="Driving authority released; select a mode again to reactivate.")
            return jsonify(ok=confirmed), 200 if confirmed else 503

    @app.before_request
    def protect_authority():
        settings_action = request.headers.get("X-PiSD-Settings-Transaction") == "1" and request.path in {
            "/api/settings/apply", "/api/camera/start", "/api/camera/stop",
            "/api/ai/load-model", "/api/ai/delete-model", "/api/ai/upload-model", "/api/ai/predict-once"}
        if request.method != "POST":
            return None
        path = request.path
        payload = request.get_json(silent=True) if path in {"/api/settings", "/api/settings/apply", "/api/ai/config"} else None
        payload = payload if isinstance(payload, dict) else {}
        group = payload.get("ai_mode")
        fixed_save = path == "/api/settings" and isinstance(group, dict) and "fixed_throttle" in group
        if path not in protected | stop_paths and not settings_action and not fixed_save:
            return None
        fence.lock.acquire()
        g.pisd_fence_locked = True
        fence._expire_if_needed()
        if fence.closing and path not in stop_paths:
            return denied("Runtime is shutting down.", 503)
        changes = payload.get("changes")
        fixed_change = (fixed_save or (path == "/api/ai/config" and "fixed_throttle" in payload)
                        or (path == "/api/settings/apply" and (
                            (isinstance(group, dict) and "fixed_throttle" in group)
                            or (isinstance(changes, dict) and "ai_mode.fixed_throttle" in changes))))
        if fixed_change or path == "/api/settings/reset":
            state = ai.status()
            if fixed_change:
                value = (payload.get("fixed_throttle") if path == "/api/ai/config" else
                         changes.get("ai_mode.fixed_throttle") if isinstance(changes, dict) and "ai_mode.fixed_throttle" in changes else
                         group.get("fixed_throttle"))
                changed = clamp_float(value, 0.0, 1.0, 0.16) != state["settings"]["fixed_throttle"]
            else:
                changed = True
            if changed and (fence.busy or state["drive_output_enabled"]):
                return denied("Deactivate AI driving before changing fixed throttle.", 409)
        if fixed_save:
            # Raw save has no runtime application; preserve its other legacy
            # behavior. The fence prevents a racing start during this write.
            return None
        if settings_action and path not in stop_paths:
            motor_state, ai_state = motor.status(), ai.status()
            if (fence.token or fence.busy or fence.neutral_unconfirmed
                    or motor_state.get("neutral_unconfirmed") is True
                    or motor_state.get("manual_lease_active") is not False
                    or ai_state.get("running") is not False or ai_state.get("drive_output_enabled") is not False
                    or any(not isinstance(motor_state.get(k), (int, float)) or not abs(motor_state[k]) <= 1e-6
                           for k in ("last_intended_left", "last_intended_right", "last_left", "last_right"))):
                return denied("STOP and confirm neutral idle output before settings changes.", 409)
        if path in stop_paths:
            fence._observe_recovery_faults()
            # STOP has priority. Revoke a live claim immediately even for
            # camera-stop/logout; full STOP routes still run their original
            # acknowledgement/error path and can retry an adapter failure.
            if fence.token:
                confirmed = fence.revoke()
                if not confirmed and path in {"/api/camera/stop", "/logout"}:
                    return denied("Neutral output not confirmed; explicit motor STOP required.",503)
            else:
                fence._invalidate()
            return None
        if fence.neutral_unconfirmed:
            return denied("Previous neutral output unconfirmed; explicit STOP required.",503)
        data = request.get_json(silent=True)
        data = data if isinstance(data,dict) else {}
        marked = request.headers.get("X-PiSD-V17") == "1" or request.headers.get("X-PiSD-Authority") is not None
        token = request.headers.get("X-PiSD-Authority")
        if path == "/api/safety/actuator-recover":
            if marked or fence.token or fence.busy:
                return denied("Recovery requires an idle unclaimed controller; stale authority is not accepted.")
            return None
        preview = path == "/api/ai/start" and str(data.get("mode","preview")).strip().lower() != "drive"
        zero_correction = path == "/api/ai/manual-correction" and all(abs(clamp_float(data.get(k,0),-1,1,0))<=1e-6 for k in ("steering","throttle"))
        if fence.recovery_requires_claim and not marked and (
                path in {"/api/control/manual", "/api/control/heartbeat", "/api/motor/test-channel",
                         "/api/motor/tune-run", "/api/ai/manual-correction"} or
                (path == "/api/ai/start" and not preview)):
            return denied("Fresh V17 driving authority required after actuator recovery.")
        if path == "/api/control/heartbeat":
            # Heartbeat already has the independent MotorService lease ID.
            # Do not consume motion sequence numbers for renewals: a renewal
            # must not supersede a queued fresh input or an AI start ticket.
            # An expired/foreign V17 owner cannot renew even a valid lease ID.
            if marked and not fence._valid_token(token):
                return denied("Driving authority expired or revoked.")
            if not marked and fence.token is not None:
                return denied("V17 owner required for manual lease renewal.")
            return None
        if path == "/api/ai/manual-throttle":
            if not marked or not fence.authorize(token, request.headers.get("X-PiSD-Sequence")):
                return denied("Current V17 authority and fresh input required.", 403)
            if data.get("safety_ack") is not True or data.get("enable_motor_output") is not True:
                return denied("Explicit motor acknowledgement required.",403)
            if not fence.ai_used or not ai.status()["drive_output_enabled"]:
                return denied("Start AI drive explicitly before manual throttle.",409)
            return None
        if marked:
            if token is None and fence.token is None and (preview or zero_correction):
                pass  # unarmed preview/zero correction never authorizes motion
            elif not fence.authorize(token,request.headers.get("X-PiSD-Sequence")):
                return denied("Authority expired, revoked or command out of order.")
            elif path in {"/api/control/manual","/api/ai/start"} and not preview:
                if data.get("safety_ack") is not True or data.get("enable_motor_output") is not True:
                    return denied("Explicit motor acknowledgement required.",403)
                if (path == "/api/control/manual" and ai.status()["drive_output_enabled"]) or (
                    path == "/api/ai/start" and motor.status()["manual_lease_active"]):
                    if not fence.revoke(reason="Conflicting driving input; fresh selection required.", recovery_fault=True):
                        return denied("Neutral output not confirmed; STOP and recover explicitly.",503)
                    return denied("Previous authority stopped. Reconfirm and issue fresh input.")
                if path == "/api/control/manual":
                    fence.manual_used = True
        elif fence.token is not None:
            return denied("V17 authority is active; STOP before using another controller.")
        elif path == "/api/control/manual":
            # Let the original route report malformed JSON or invalid hardware
            # acknowledgement without revoking an unrelated admitted AI start.
            if request.data and not isinstance(request.get_json(silent=True), dict):
                return None
            if motor.hardware_enabled and any(
                abs(clamp_float(data.get(k, 0.0), -1.0, 1.0, 0.0)) > 1e-6
                for k in ("steering", "throttle")
            ) and (data.get("safety_ack") is not True or data.get("enable_motor_output") is not True):
                return None
            # New manual intent supersedes any previously admitted legacy AI
            # start still preparing a model. Keep legacy API body/lease contract.
            fence._invalidate()
        if fence.qualification_mode and marked and token is not None and fence._valid_token(token):
            motor._qualification_enter(token)
            g.pisd_qualification_scope = True
        # Timed legacy tests must not hold the fence lock while sleeping.
        # Keep claims excluded until they finish; STOP still works.
        if path in long_legacy or path == "/api/ai/start":
            fence.busy += 1
            g.pisd_fence_busy = True
            if path == "/api/ai/start":
                g.pisd_start_ticket = (fence.epoch, fence.sequence, token if marked else None)
            g.pisd_fence_locked = False
            fence.lock.release()
        return None

    @app.after_request
    def observe_stop_confirmation(response):
        # HTTP motion failure revokes a live claim without acquiring the fence
        # from inside the motor lock. Async failures are observed by its timer.
        if getattr(g, "pisd_fence_locked", False):
            fence._observe_recovery_faults()
        if getattr(g, "pisd_fence_locked", False) and motor.output_inhibited() and fence.token:
            fence._expire_if_needed()
        if request.method == "POST" and request.path == "/api/control/stop" and getattr(g,"pisd_fence_locked",False):
            data = response.get_json(silent=True)
            if isinstance(data,dict) and data.get("ok") is True and response.status_code == 200:
                fence.neutral_unconfirmed = False
        return response

    @app.teardown_request
    def release_authority(_error):
        if getattr(g, "pisd_qualification_scope", False):
            motor._qualification_leave()
            g.pisd_qualification_scope = False
        if getattr(g,"pisd_fence_busy",False):
            with fence.lock:
                fence.busy -= 1
            g.pisd_fence_busy = False
        if getattr(g,"pisd_fence_locked",False):
            g.pisd_fence_locked = False
            fence.lock.release()

    return fence
