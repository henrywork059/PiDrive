"""Stationary AI06 measurement application; no driving routes or physical motor adapter.

Uses the production camera, inference and recording services in a disposable
workspace. A report is measurement evidence, never a qualification token.
"""
from __future__ import annotations

import copy
import hashlib
import json
import math
import os
import platform
import shutil
import statistics
import tempfile
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

from pisd import __version__
from pisd.core.access_control import configured_access_token, configured_operator_pin, install_access_control
from pisd.core.model_manifest import manifest_path
from pisd.core.settings_manager import SettingsManager
from pisd.services.ai_drive_service import AIDriveService
from pisd.services.camera_service import CameraService
from pisd.services.motor_service import MotorService
from pisd.services.recording_service import RecordingService

DURATION_SECONDS = 180
# Diagnostic admission/connection limits only; NOT motion deadlines.
PREVIEW_WAIT_SECONDS = 15
ACTIVE_STATES = {"preparing", "waiting_preview", "measuring", "finalising"}


def sha256(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def fingerprint(settings, model_sha, manifest_sha, source_hashes, backend):
    # Conservative: any saved configuration change invalidates identity.
    payload = {"settings": settings, "model_sha256": model_sha,
               "manifest_sha256": manifest_sha, "source_sha256": source_hashes,
               "backend": backend, "version": __version__}
    return hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":"),
                                     allow_nan=False).encode("utf-8")).hexdigest()


def latency_summary(values):
    if not values:
        return None
    ordered = sorted(values)
    if not all(math.isfinite(v) and v >= 0 for v in ordered):
        raise ValueError("Invalid latency measurement.")
    def percentile(p):
        return ordered[max(0, math.ceil(p * len(ordered)) - 1)]
    return {"count": len(ordered), "mean_ms": statistics.mean(ordered),
            "median_ms": statistics.median(ordered), "p95_ms": percentile(.95),
            "p99_ms": percentile(.99), "max_ms": ordered[-1]}


def system_sample():
    """Process CPU, current resident memory and SoC temperature when observable."""
    rss = temperature = None
    try:
        for line in Path("/proc/self/status").read_text().splitlines():
            if line.startswith("VmRSS:"):
                rss = int(line.split()[1]) * 1024
                break
    except (OSError, ValueError, IndexError):
        pass
    try:
        temperature = float(Path("/sys/class/thermal/thermal_zone0/temp").read_text()) / 1000
        if not math.isfinite(temperature):
            temperature = None
    except (OSError, ValueError):
        pass
    return {"monotonic_ns": time.monotonic_ns(), "process_cpu_ns": time.process_time_ns(),
            "process_rss_bytes": rss, "temperature_c": temperature}


class Benchmark:
    def __init__(self, source_root, defaults_path, *, physical_camera=False, emulator=None):
        self.source_root = Path(source_root).resolve()
        self.defaults_path = Path(defaults_path).resolve()
        self.physical_camera = physical_camera
        self.emulator = emulator
        self.lock = threading.RLock()
        self.cancelled = threading.Event()
        self.worker = None
        self.camera = None
        self.preview_owner = None
        self.preview_frames = 0
        self.preview_last_at = 0.0
        self.report = None
        self.state = "idle"
        self.message = "No measurement started."
        self.elapsed = 0.0
        self.cleanup_blocked = False
        self.run_id = None

    def status(self):
        with self.lock:
            return {"state": self.state, "message": self.message,
                    "run_id": self.run_id, "duration_seconds": DURATION_SECONDS,
                    "elapsed_seconds": self.elapsed, "preview_frames_sent": self.preview_frames,
                    "report_available": self.report is not None and self.state not in ACTIVE_STATES,
                    "physical_camera_requested": self.physical_camera,
                    "motor_hardware_enabled": False, "driving_available": False,
                    "qualification_granted": False, "cleanup_blocked": self.cleanup_blocked,
                    "summary": ({key: self.report.get(key) for key in (
                        "inference_latency", "inference_fps", "camera_fps", "preview_server_fps",
                        "recorded_frames", "recording_observed_fps", "camera_dropped_or_empty",
                        "process_cpu_percent", "peak_observed_rss_bytes", "max_observed_temperature_c",
                        "frame_capture_age_ms", "configuration_fingerprint")}
                        if self.report is not None and self.state not in ACTIVE_STATES else None)}

    def start(self, acknowledgement):
        with self.lock:
            if acknowledgement is not True:
                raise ValueError("Explicit stationary and isolated motor-power confirmation required.")
            if self.cleanup_blocked or (self.worker is not None and self.worker.is_alive()):
                raise RuntimeError("Measurement already active or cleanup unconfirmed; restart diagnostics.")
            self.cancelled.clear()
            self.preview_owner = None
            self.preview_frames = 0
            self.preview_last_at = 0.0
            self.run_id = uuid.uuid4().hex
            self.elapsed = 0.0
            self.report = None
            self.state, self.message = "preparing", "Preparing isolated services and model."
            self.worker = threading.Thread(target=self._run, name="PiSD-AI06-measurement", daemon=True)
            self.worker.start()
            return self.status()

    def cancel(self, run_id):
        with self.lock:
            if not run_id or run_id != self.run_id or self.state not in ACTIVE_STATES:
                raise RuntimeError("Measurement session changed or is no longer active.")
            self.cancelled.set()
            return self.status()

    def _phase(self, state, message):
        with self.lock:
            self.state, self.message = state, message

    def _check_cancel(self):
        if self.cancelled.is_set():
            raise InterruptedError("Measurement cancelled.")

    def _copy_input(self, source, destination):
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, destination)
        value = sha256(destination)
        if sha256(source) != value:
            raise RuntimeError("Input changed while taking the diagnostic snapshot.")
        return value

    def _snapshot(self, workspace):
        config = self.source_root / "config" / "runtime_settings.json"
        config_hash = self._copy_input(config, workspace / "runtime_settings.json")
        defaults_hash = self._copy_input(self.defaults_path, workspace / "defaults.json")
        defaults = json.loads((workspace / "defaults.json").read_text(encoding="utf-8"))
        if not isinstance(defaults, dict):
            raise ValueError("Invalid defaults.")
        manager = SettingsManager(workspace / "runtime_settings.json", defaults)
        recovery = manager.recovery_status()
        if recovery.get("warning") or recovery.get("write_blocked"):
            raise RuntimeError("Saved settings could not be read without recovery.")
        settings = manager.get()
        model_id = settings.get("ai_mode", {}).get("model_id", "")
        if not model_id:
            raise ValueError("Load and save the intended AI model before restarting into Diagnostics.")
        model_root = (self.source_root / "models").resolve()
        model = (model_root / model_id).resolve(strict=True)
        relative = model.relative_to(model_root)
        if model.suffix.lower() not in (".tflite", ".keras"):
            raise ValueError("A supported steering-control TFLite or Keras model is required.")
        sidecar = manifest_path(model)
        if sidecar.resolve(strict=True).parent != model.parent:
            raise ValueError("Model manifest must be adjacent to the model.")
        target = workspace / "models" / relative
        model_hash = self._copy_input(model, target)
        manifest_hash = self._copy_input(sidecar, manifest_path(target))
        return settings, str(relative).replace(os.sep, "/"), {
            "runtime_settings": config_hash, "defaults": defaults_hash,
            "model": model_hash, "manifest": manifest_hash}

    def _run(self):
        workspace = camera = ai = motor = recording = None
        record_started = False
        result_state = "failed"
        report = {"schema": 1, "run_id": self.run_id, "measurement_only": True,
                  "production_deadline_selected": False, "qualification_granted": False,
                  "physical_output_measured": False, "motor_hardware_enabled": False,
                  "physical_camera_requested": self.physical_camera,
                  "platform": platform.platform(), "python": platform.python_version(),
                  "duration_target_seconds": DURATION_SECONDS, "samples": [],
                  "resources": [], "cleanup_errors": [], "status": "failed"}
        try:
            self._check_cancel()
            if self.physical_camera and platform.machine().lower() not in ("aarch64", "arm64", "armv7l", "armv6l"):
                raise RuntimeError("Physical camera measurement requires the ARM target.")
            # Same filesystem as the current installation, outside the normal
            # recordings/models/config directories. Never writes to those inputs.
            workspace = Path(tempfile.mkdtemp(prefix=".pisd-ai06-", dir=self.source_root))
            settings, model_id, hashes = self._snapshot(workspace)
            report["input_sha256"] = hashes
            report["model_id"] = model_id
            ai = AIDriveService(workspace, settings.get("ai_mode", {}))
            loaded = ai.load_model(model_id)
            if loaded.get("ok") is not True:
                raise RuntimeError(loaded.get("message", "Model load failed."))
            ai_state = ai.status()
            if ai_state.get("model_ready") is not True or ai_state.get("model_manifest") is None:
                raise RuntimeError("Validated model manifest required.")
            backend = ai_state["backend_detail"]
            package = Path(__file__).resolve().parents[1]
            source_paths = sorted(path for path in package.rglob("*.py") if path.is_file())
            source_hashes = {path.relative_to(package).as_posix(): sha256(path) for path in source_paths}
            # Instrument only this isolated AI instance. This wall-clock age
            # is not sensor exposure latency; inconsistent samples are unknown.
            original_get_frame = ai._get_frame_info
            current_frame_observation = {}
            def observe_frame(*args, **kwargs):
                frame, sequence, captured_at, size = original_get_frame(*args, **kwargs)
                age_ms = None
                try:
                    captured = datetime.fromisoformat(captured_at.replace("Z", "+00:00"))
                    candidate = (datetime.now(timezone.utc) - captured).total_seconds() * 1000
                    if math.isfinite(candidate) and candidate >= 0:
                        age_ms = candidate
                except (TypeError, ValueError, AttributeError, OverflowError):
                    pass
                current_frame_observation.clear()
                current_frame_observation.update(frame_capture_age_ms=age_ms,
                                                 frame_observed_ns=time.monotonic_ns(),
                                                 observed_frame_seq=sequence)
                return frame, sequence, captured_at, size
            ai._get_frame_info = observe_frame
            report.update(source_sha256=source_hashes, model_backend=backend,
                          configuration_fingerprint=fingerprint(settings, hashes["model"],
                                                               hashes["manifest"], source_hashes, backend))
            camera = CameraService(settings.get("camera", {}), hardware_enabled=self.physical_camera,
                                   frame_provider=self.emulator.render_frame if self.emulator is not None else None)
            # The recorder consumes real motor-service status but this instance
            # cannot construct GPIO drivers or send output to an emulator sink.
            motor = MotorService(settings.get("motor", {}), hardware_enabled=False)
            if motor.requested_hardware or motor.hardware_enabled:
                raise RuntimeError("Hardware-disabled diagnostic boundary not confirmed.")
            recording = RecordingService(workspace, settings_provider=lambda: copy.deepcopy(settings),
                                         source_metadata={"kind": "diagnostic_only", "physical_camera": self.physical_camera})
            ok, reason = camera.start()
            expected = "picamera2" if self.physical_camera else ("emulator" if self.emulator is not None else "simulation")
            if not ok or camera.backend != expected:
                raise RuntimeError("Requested camera unavailable: " + reason)
            rate = float(ai_state["settings"]["update_hz"])
            record_rate = float(settings["manual_drive"]["recording_fps"])
            report.update(camera_backend=camera.backend, camera_config=camera.get_config(),
                          update_hz=rate, recording_fps=record_rate)
            with self.lock:
                self.camera = camera
                self.state, self.message = "waiting_preview", "Waiting for live browser preview."
            preview_limit = time.monotonic() + PREVIEW_WAIT_SECONDS
            while True:
                self._check_cancel()
                with self.lock:
                    if self.preview_frames > 0:
                        break
                if time.monotonic() >= preview_limit:
                    raise RuntimeError("Live preview did not connect.")
                self.cancelled.wait(.05)
            started = recording.start(camera, motor, label="ai06_diagnostic", fps=record_rate,
                                      command_source="v17_actual_command", ai_status_provider=ai.status)
            if started.get("ok") is not True:
                raise RuntimeError(started.get("message", "Recording start failed."))
            record_started = True
            self._phase("measuring", "Camera, live preview, inference and recording active.")
            begin = time.monotonic()
            report["measurement_started_ns"] = time.monotonic_ns()
            cpu_begin = time.process_time_ns()
            due = begin
            prior_resource = 0.0
            camera_before = camera.get_fps_stats()
            with self.lock:
                preview_before = self.preview_frames
            while time.monotonic() - begin < DURATION_SECONDS:
                self._check_cancel()
                now = time.monotonic()
                if now < due:
                    self.cancelled.wait(min(.05, due - now))
                    continue
                with self.lock:
                    self.elapsed = now - begin
                    preview_age = now - self.preview_last_at
                if preview_age > PREVIEW_WAIT_SECONDS:
                    raise RuntimeError("Live preview disconnected or stalled.")
                if camera.backend != expected or not camera.running:
                    raise RuntimeError("Camera stopped or changed backend.")
                if motor.hardware_enabled or motor.requested_hardware:
                    raise RuntimeError("Diagnostic motor boundary lost.")
                row = {"started_ns": time.monotonic_ns()}
                report["samples"].append(row)
                # Actual production preview inference and freshness logic; no
                # motor service passed, no drive start, no authority acquired.
                prediction = ai.predict_once(camera, drive=False)
                row["finished_ns"] = time.monotonic_ns()
                if prediction.get("ok") is not True:
                    raise RuntimeError(prediction.get("message", "Inference failed."))
                observed = prediction["ai"]
                if observed.get("drive_output_enabled") is not False:
                    raise RuntimeError("Unexpected drive state in diagnostic.")
                if current_frame_observation.get("observed_frame_seq") != observed["last_frame_seq"]:
                    raise RuntimeError("Inference frame identity mismatch.")
                row.update(current_frame_observation)
                row.update(frame_seq=observed["last_frame_seq"],
                           reused=prediction.get("prediction_reused") is True,
                           inference_ms=observed["last_inference_ms"],
                           frame_progress_age_s=observed.get("camera_frame_age_s"))
                # This age is time since observed frame progress, NOT physical
                # capture-to-inference latency. Preserve that distinction.
                if now - prior_resource >= 1:
                    sample = system_sample()
                    rec = recording.status()
                    if rec.get("running") is not True or rec.get("last_error"):
                        raise RuntimeError(rec.get("last_error") or "Recording stopped unexpectedly.")
                    sample.update(recorded_frames=rec["frame_count"], camera=camera.get_fps_stats())
                    with self.lock:
                        sample["preview_frames_sent"] = self.preview_frames
                    report["resources"].append(sample)
                    prior_resource = now
                due = now + 1.0 / rate  # bounded, no catch-up bursts
            finish = time.monotonic()
            report["measurement_finished_ns"] = time.monotonic_ns()
            elapsed = finish - begin
            with self.lock:
                preview_delta = self.preview_frames - preview_before
                self.elapsed = elapsed
            camera_after = camera.get_fps_stats()
            rec = recording.status()
            fresh = [r for r in report["samples"] if not r["reused"]]
            if not fresh or preview_delta <= 0 or rec.get("frame_count", 0) <= 0 or rec.get("running") is not True or rec.get("last_error"):
                raise RuntimeError("Incomplete concurrent workload evidence.")
            ages = [r["frame_capture_age_ms"] for r in report["samples"] if r.get("frame_capture_age_ms") is not None]
            rss = [r["process_rss_bytes"] for r in report["resources"] if r["process_rss_bytes"] is not None]
            temperatures = [r["temperature_c"] for r in report["resources"] if r["temperature_c"] is not None]
            report.update(elapsed_seconds=elapsed, inference_latency=latency_summary([r["inference_ms"] for r in fresh]),
                          frame_capture_age_ms=latency_summary(ages),
                          process_cpu_percent=100 * (time.process_time_ns() - cpu_begin) / (elapsed * 1e9),
                          peak_observed_rss_bytes=max(rss, default=None),
                          max_observed_temperature_c=max(temperatures, default=None),
                          inference_fps=len(fresh) / elapsed, reused_predictions=len(report["samples"]) - len(fresh),
                          camera_fps=(camera_after["frame_seq"] - camera_before["frame_seq"]) / elapsed,
                          camera_dropped_or_empty=camera_after["frames_dropped_or_empty"] - camera_before["frames_dropped_or_empty"],
                          preview_frames_sent=preview_delta, preview_server_fps=preview_delta / elapsed,
                          browser_decoded_fps=None, recorded_frames=rec["frame_count"],
                          recording_observed_fps=rec["frame_count"] / elapsed)
            self._check_cancel()
            result_state = "measurement_complete_not_qualification"
        except InterruptedError as exc:
            result_state = "cancelled"
            report["error"] = str(exc)
        except Exception as exc:
            report["error"] = str(exc)
        finally:
            self._phase("finalising", "Stopping isolated recording and camera.")
            with self.lock:
                self.camera = None
            # If start partially succeeded, finalise the active session too.
            if recording is not None and not record_started:
                try:
                    record_started = bool(recording.status().get("active_session"))
                except Exception as exc:
                    report["cleanup_errors"].append("Recording state: " + str(exc))
            for label, action in (
                ("recording", recording.stop if record_started else None),
                ("camera", camera.stop if camera is not None else None),
                ("AI", ai.stop if ai is not None else None),
                ("virtual motor", motor.close if motor is not None else None),
            ):
                if action is None:
                    continue
                try:
                    stopped = action()
                    if isinstance(stopped, dict) and stopped.get("ok") is not True:
                        raise RuntimeError(stopped.get("message", "Stop refused."))
                    if isinstance(stopped, tuple) and stopped[0] is not True:
                        raise RuntimeError(str(stopped))
                except Exception as exc:
                    report["cleanup_errors"].append(label + ": " + str(exc))
            if report["cleanup_errors"]:
                result_state = "failed"
                if workspace is not None:
                    report["retained_diagnostic_workspace"] = str(workspace)
                with self.lock:
                    self.cleanup_blocked = True
            elif workspace is not None:
                try:
                    shutil.rmtree(workspace)
                except OSError as exc:
                    result_state = "failed"
                    report["cleanup_errors"].append(str(exc))
                    report["retained_diagnostic_workspace"] = str(workspace)
                    with self.lock:
                        self.cleanup_blocked = True
            report["status"] = result_state
            with self.lock:
                self.report = report
                self.state = result_state
                self.message = (report.get("error") or "; ".join(report["cleanup_errors"])
                                or "Measurement complete. Not physical qualification.")

    def preview(self, run_id):
        """Single bounded preview owner; counts server-emitted frames, not browser FPS."""
        owner = object()
        with self.lock:
            if run_id != self.run_id or self.state not in ACTIVE_STATES or self.preview_owner is not None:
                return None
            self.preview_owner = owner

        def frames():
            seq = None
            last_sent = 0.0
            try:
                while not self.cancelled.is_set():
                    with self.lock:
                        if self.run_id != run_id or self.state not in ACTIVE_STATES or self.state == "finalising":
                            return
                        camera = self.camera
                    if camera is None:
                        self.cancelled.wait(.05)
                        continue
                    frame, observed, _, _ = camera.wait_for_jpeg_frame(seq, timeout=1)
                    if not frame or observed == seq:
                        self.cancelled.wait(.03)
                        continue
                    seq = observed
                    now = time.monotonic()
                    interval = 1 / max(1, min(60, camera.config.live_preview_fps))
                    if now - last_sent < interval:
                        continue
                    last_sent = now
                    with self.lock:
                        if self.run_id != run_id or self.preview_owner is not owner:
                            return
                        self.preview_frames += 1
                        self.preview_last_at = now
                    yield b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + frame + b"\r\n"
            finally:
                with self.lock:
                    if self.preview_owner is owner:
                        self.preview_owner = None
        return frames()


def create_diagnostics_app(source_root, defaults_path, *, physical_camera=False, emulator=None, emulator_frame_port=None):
    from flask import Flask, Response, jsonify, redirect, render_template, request, url_for
    token, pin = configured_access_token(), configured_operator_pin()
    web = Path(__file__).resolve().parents[1] / "web"
    app = Flask(__name__, template_folder=str(web / "templates"), static_folder=str(web / "static"),
                static_url_path="/testing/static")
    app.config["pisd_runtime_mode"] = "emulator" if emulator is not None else "diagnostics_only"
    install_access_control(app, token, operator_pin=pin, emulator_frame_port=emulator_frame_port)
    benchmark = Benchmark(source_root, defaults_path, physical_camera=physical_camera, emulator=emulator)
    app.config["pisd_ai06_benchmark"] = benchmark

    # Access-control login redirects to v17_drive. Here it is a diagnostic-only
    # redirect; the normal app and its entire motor/authority routes are absent.
    @app.get("/")
    @app.get("/drive")
    def v17_drive():
        return redirect(url_for("diagnostics_settings"))

    @app.get("/settings")
    def diagnostics_settings():
        return render_template("ai06_diagnostics.html", physical_camera=physical_camera,
                               duration=DURATION_SECONDS)

    @app.get("/api/diagnostics/ai06/status")
    def status():
        return jsonify(benchmark.status())

    @app.post("/api/diagnostics/ai06/start")
    def start():
        data = request.get_json(silent=True)
        try:
            return jsonify(benchmark.start(data.get("stationary_motor_power_isolated") if isinstance(data, dict) else None)), 202
        except ValueError as exc:
            return jsonify(ok=False, message=str(exc)), 400
        except RuntimeError as exc:
            return jsonify(ok=False, message=str(exc)), 409

    @app.post("/api/diagnostics/ai06/cancel")
    def cancel():
        data = request.get_json(silent=True)
        try:
            return jsonify(benchmark.cancel(data.get("run_id") if isinstance(data, dict) else None))
        except RuntimeError as exc:
            return jsonify(ok=False, message=str(exc)), 409

    @app.get("/api/diagnostics/ai06/preview")
    def preview():
        stream = benchmark.preview(request.args.get("run_id"))
        if stream is None:
            return jsonify(ok=False, message="Preview not available or already connected."), 409
        return Response(stream, mimetype="multipart/x-mixed-replace; boundary=frame")

    @app.get("/api/diagnostics/ai06/report")
    def report():
        with benchmark.lock:
            if benchmark.report is None or benchmark.state in ACTIVE_STATES:
                return jsonify(ok=False, message="No final measurement report."), 409
            data = copy.deepcopy(benchmark.report)
        response = jsonify(data)
        response.headers["Content-Disposition"] = 'attachment; filename="pisd-ai06-' + data["run_id"] + '.json"'
        return response

    return app
