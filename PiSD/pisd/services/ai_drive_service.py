from __future__ import annotations

from pisd.core.latency_metrics import RollingLatency
from pisd.core.model_manifest import inspect_manifest, manifest_path, sha256_model, validate_manifest

import atexit
import importlib.util
import json
import math
import re
import shutil
import sys
import threading
from contextlib import nullcontext
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from pisd.core.errors import ErrorReport, ErrorReporter, PiSDErrorCodes, ok_payload, report_payload
from pisd.core.value_utils import clamp_float
from pisd.services.motor_service import StaleOutputGeneration
from pisd.core.ai_progress_watchdog import ProvisionalAIProgressWatchdog, ProgressRejected


MODEL_EXTENSIONS = {".tflite", ".keras", ".h5", ".onnx", ".pt"}


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class AIDriveService:
    """AI-mode runtime coordinator for behavioural-cloning style driving.

    PiSD's AI mode deliberately replaces the earlier scripted autopilot concept.
    It expects a trained model generated from Manual Drive recordings where each
    frame has steering/throttle labels. The service owns model selection/loading,
    prediction status, and the safety limiter that must sit between model output
    and motor output.
    """

    def __init__(self, project_root: Path | str, settings: dict[str, Any] | None = None, models_dir_name: str = "models", *, qualify_ai_watchdog: bool = False,
                 qualify_unified_ai_watchdog: bool = False):
        if type(qualify_ai_watchdog) is not bool:
            raise ValueError("Explicit boolean watchdog qualification flag required.")
        if type(qualify_unified_ai_watchdog) is not bool or (qualify_unified_ai_watchdog and not qualify_ai_watchdog):
            raise ValueError("Unified watchdog requires explicit isolated D02 qualification.")
        self._qualify_ai_watchdog = qualify_ai_watchdog
        self._qualify_unified_ai_watchdog = qualify_unified_ai_watchdog
        self._qualification_watchdog = None
        self._qualification_watchdog_sequence = 0
        self.project_root = Path(project_root)
        self.models_dir = self.project_root / models_dir_name
        self.errors = ErrorReporter("ai_mode")
        self._lock = threading.RLock()
        self._inference_lock = threading.RLock()
        self._visual_prediction_active = False
        self._visual_prediction_epoch = 0
        self._unified_start_sequence = 0
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._settings: dict[str, Any] = {}
        self._model_id = ""
        self._model_path: Path | None = None
        self._backend = "none"
        self._backend_detail = ""
        self._pending_backend_detail = ""
        self._model: Any = None
        self._input_details: Any = None
        self._output_details: Any = None
        self._input_size = (160, 120)  # width, height fallback
        self._input_dtype_name = "float32"
        self._output_names: list[str] = []
        self._model_loaded = False
        self._model_ready = False
        self._active_manifest = None
        self._manifest_warning = "No model loaded."
        self._running = False
        self._mode = "idle"  # idle | preview | drive
        self._drive_output_enabled = False
        self._drive_motor_generation = None
        self._last_actuator_fault = None
        self._last_frame_seq = 0
        self._last_fresh_frame_seq = 0
        self._last_fresh_frame_monotonic: float | None = None
        self._camera_frame_fault_latched = False
        self._last_inference_frame_seq = 0
        self._last_prediction_reused = False
        self._prediction_reuse_count = 0
        self._loop_consecutive_failures = 0
        self._last_raw = {"steering": 0.0, "throttle": 0.0}
        self._last_mixed = {"steering": 0.0, "throttle": 0.0}
        self._last_safe = {"steering": 0.0, "throttle": 0.0}
        self._last_motor = {"left": 0.0, "right": 0.0}
        self._manual_correction = {"steering": 0.0, "throttle": 0.0, "source": "idle", "updated_at_utc": ""}
        self._manual_correction_at = 0.0
        self._manual_throttle = 0.0
        self._manual_throttle_deadline = 0.0
        self._last_prediction_at = ""
        self._last_inference_ms = 0.0
        self.performance = RollingLatency(('decode', 'resize', 'inference', 'postprocess', 'motor_apply', 'controller_loop'))
        self._last_loop_hz = 0.0
        self._last_error = ""
        self._last_error_code = PiSDErrorCodes.OK
        self.apply_settings(settings or {})
        atexit.register(self.close)

    def _record_error(
        self,
        code: str,
        message: str,
        *,
        severity: str = "error",
        context: dict[str, Any] | None = None,
        exc: BaseException | None = None,
    ) -> ErrorReport:
        report = self.errors.report(code, message, severity=severity, context=context, exc=exc)
        self._last_error = report.message
        self._last_error_code = report.code
        return report

    def apply_settings(self, settings: dict[str, Any] | None) -> dict[str, Any]:
        data = dict(settings or {})
        with self._lock:
            if (self._qualify_ai_watchdog and self._drive_output_enabled
                    and clamp_float(data.get("update_hz", self._settings.get("update_hz",20.0)),1.,60.,20.) != 20.):
                raise ValueError("STOP before changing the D02 qualification profile.")
            if (self._drive_output_enabled and "fixed_throttle" in data
                    and clamp_float(data["fixed_throttle"], 0.0, 1.0, 0.16) != self._settings.get("fixed_throttle")):
                raise ValueError("Deactivate AI driving before changing fixed throttle.")
            prior_mode = self._settings.get("output_mode")
            next_mode = data.get("output_mode", prior_mode)
            if self._drive_output_enabled and prior_mode != next_mode and "steering_manual_throttle" in (prior_mode, next_mode):
                raise ValueError("STOP before changing manual-throttle mode.")
            self._settings = {
                "model_id": str(data.get("model_id", self._settings.get("model_id", "")) or "").strip().replace("\\", "/"),
                "max_throttle": clamp_float(data.get("max_throttle", self._settings.get("max_throttle", 0.22)), 0.0, 1.0, 0.22),
                "max_steering": clamp_float(data.get("max_steering", self._settings.get("max_steering", 0.70)), 0.0, 1.0, 0.70),
                "fixed_throttle": clamp_float(data.get("fixed_throttle", self._settings.get("fixed_throttle", 0.16)), 0.0, 1.0, 0.16),
                "steering_smoothing": clamp_float(data.get("steering_smoothing", self._settings.get("steering_smoothing", 0.35)), 0.0, 1.0, 0.35),
                "throttle_smoothing": clamp_float(data.get("throttle_smoothing", self._settings.get("throttle_smoothing", 0.25)), 0.0, 1.0, 0.25),
                "manual_correction_enabled": str(data.get("manual_correction_enabled", self._settings.get("manual_correction_enabled", False))).lower() in {"true", "1", "yes", "on"},
                "manual_mix_percent": clamp_float(data.get("manual_mix_percent", self._settings.get("manual_mix_percent", 50.0)), 0.0, 100.0, 50.0),
                "manual_correction_timeout_s": clamp_float(data.get("manual_correction_timeout_s", self._settings.get("manual_correction_timeout_s", 0.75)), 0.1, 3.0, 0.75),
                "update_hz": clamp_float(data.get("update_hz", self._settings.get("update_hz", 20.0)), 1.0, 60.0, 20.0),
                "command_timeout_s": clamp_float(data.get("command_timeout_s", self._settings.get("command_timeout_s", 0.75)), 0.2, 3.0, 0.75),
                "output_mode": str(data.get("output_mode", self._settings.get("output_mode", "steering_and_throttle")) or "steering_and_throttle"),
                "preview_only_by_default": str(data.get("preview_only_by_default", self._settings.get("preview_only_by_default", True))).lower() not in {"false", "0", "no", "off"},
                # PiSD_0_5_12: motor output enable is passed to start() as a live safety acknowledgement, not persisted in settings.
                "motor_output_enabled": False,
            }
            if self._settings["output_mode"] not in {"steering_only", "steering_and_throttle", "steering_manual_throttle"}:
                self._settings["output_mode"] = "steering_and_throttle"
            if prior_mode != self._settings["output_mode"]:
                self._manual_throttle = self._manual_throttle_deadline = 0.0
            if not self._settings.get("manual_correction_enabled"):
                self._manual_correction = {"steering": 0.0, "throttle": 0.0, "source": "disabled", "updated_at_utc": ""}
                self._manual_correction_at = 0.0
        return self.status()

    def _manual_correction_status_locked(self) -> dict[str, Any]:
        settings = dict(self._settings)
        manual = dict(self._manual_correction)
        timeout_s = clamp_float(settings.get("manual_correction_timeout_s", 0.75), 0.1, 3.0, 0.75)
        age_s: float | None = None
        if self._manual_correction_at:
            age_s = max(0.0, time.monotonic() - float(self._manual_correction_at))
        active = bool(settings.get("manual_correction_enabled") and age_s is not None and age_s <= timeout_s)
        manual.update({
            "enabled": bool(settings.get("manual_correction_enabled")),
            "active": active,
            "mix_percent": clamp_float(settings.get("manual_mix_percent", 50.0), 0.0, 100.0, 50.0),
            "age_s": age_s,
            "timeout_s": timeout_s,
        })
        if not active:
            manual["steering"] = 0.0
            manual["throttle"] = 0.0
        return manual

    def safety_status(self) -> dict[str, Any]:
        """U28 schema-v1 safety contract for this process's AI camera-fault latch."""
        with self._lock:
            latched = bool(self._camera_frame_fault_latched)
            worker_alive = bool(self._thread and self._thread.is_alive())
            running = bool(self._running and worker_alive)
            revoked = bool(self._qualification_watchdog and self._qualification_watchdog.status()["state"] != "armed")
            return {
                **({"watchdog_motion_revoked": revoked} if self._qualify_ai_watchdog else {}),
                "schema_version": 1,
                "component": "PiSD",
                "state": "latched" if latched else ("running" if running else "ready"),
                "latched": latched,
                "motion_allowed": not latched and not (revoked and running),
                "rearm_required": latched,
                "rearm_available": bool(latched and not worker_alive),
                "reason": "AI camera-frame timeout; wait for new frames and confirm rearm." if latched else "",
            }

    def rearm_camera_fault(self, camera_service: Any, motor_service: Any, *, confirm: Any = False) -> dict[str, Any]:
        """Clear a stale-camera latch only while idle, with a fresh frame and stopped motors."""
        if confirm is not True:
            return {"ok": False, "message": "Explicit confirm=true is required to rearm.", "safety": self.safety_status()}
        with self._lock:
            if self._running or (self._thread and self._thread.is_alive()):
                return {"ok": False, "message": "Stop AI mode before rearming.", "safety": self.safety_status()}
            if not self._camera_frame_fault_latched:
                return {"ok": True, "message": "No active camera-fault latch.", "safety": self.safety_status()}
        if not bool(getattr(camera_service, "running", False)):
            return {"ok": False, "message": "Camera is not running; cannot verify recovery.", "safety": self.safety_status()}
        try:
            _, last_seq, _, _ = camera_service.get_jpeg_frame_info()
            new_frame, fresh_seq, _, _ = camera_service.wait_for_jpeg_frame(last_seq=last_seq, timeout=0.5)
            if new_frame is None or int(fresh_seq or 0) == int(last_seq or 0):
                return {"ok": False, "message": "No new camera frame arrived; safety remains latched.", "safety": self.safety_status()}
            if motor_service.stop() is False:
                raise RuntimeError("Motor adapter did not confirm zero output.")
        except Exception as exc:
            return {"ok": False, "message": f"Rearm refused: camera/motor check failed: {exc}", "safety": self.safety_status()}
        with self._lock:
            if self._running or (self._thread and self._thread.is_alive()):
                return {"ok": False, "message": "AI became active; safety remains latched.", "safety": self.safety_status()}
            self._camera_frame_fault_latched = False
            self._last_fresh_frame_seq = 0
            self._last_fresh_frame_monotonic = None
            self._last_inference_frame_seq = 0
            self._last_prediction_at = ""
            self._last_motor = {"left": 0.0, "right": 0.0}
            self._last_raw = {"steering": 0.0, "throttle": 0.0}
            self._last_mixed = {"steering": 0.0, "throttle": 0.0}
            self._last_safe = {"steering": 0.0, "throttle": 0.0}
        return {"ok": True, "message": "Camera fault rearmed at zero; start AI again with a fresh acknowledgement.", "safety": self.safety_status()}

    def status(self) -> dict[str, Any]:
        with self._lock:
            frame_age_s = (
                None if self._last_fresh_frame_monotonic is None
                else max(0.0, time.monotonic() - self._last_fresh_frame_monotonic)
            )
            frame_timeout_s = float(self._settings.get("command_timeout_s", 0.75))
            wd_status = self._qualification_watchdog.status() if self._qualification_watchdog else None
            data = {
                **({"qualification_watchdog": wd_status, "qualification_watchdog_sequence": self._qualification_watchdog_sequence} if self._qualify_ai_watchdog else {}),
                "models_dir": str(self.models_dir),
                "running": bool(self._running and self._thread and self._thread.is_alive()),
                "mode": self._mode,
                "drive_output_enabled": bool(self._drive_output_enabled and (wd_status is None or wd_status["state"] == "armed")),
                "last_frame_seq": int(self._last_frame_seq),
                # Public diagnostic epoch only, not an authority credential.
                "manual_visual_epoch": self._visual_prediction_epoch,
                "visual_prediction_active": self._visual_prediction_active,
                "unified_start_sequence": self._unified_start_sequence,
                "camera_frame_age_s": frame_age_s,
                "camera_frame_timeout_s": frame_timeout_s,
                "camera_frame_stale": bool(self._camera_frame_fault_latched or (frame_age_s is not None and frame_age_s > frame_timeout_s)),
                "camera_frame_fault_latched": bool(self._camera_frame_fault_latched),
                "last_inference_frame_seq": int(self._last_inference_frame_seq),
                "last_prediction_reused": bool(self._last_prediction_reused),
                "prediction_reuse_count": int(self._prediction_reuse_count),
                "loop_consecutive_failures": int(self._loop_consecutive_failures),
                "model_id": self._model_id,
                "model_path": str(self._model_path or ""),
                "model_loaded": bool(self._model_loaded),
                "model_ready": bool(self._model_ready),
                "model_manifest": self._active_manifest,
                "model_manifest_warning": self._manifest_warning,
                "backend": self._backend,
                "backend_detail": self._backend_detail,
                "runtime_support": self.runtime_diagnostics(),
                "input_size": {"width": self._input_size[0], "height": self._input_size[1]},
                "input_dtype": self._input_dtype_name,
                "output_names": list(self._output_names),
                "piTrainer_export_compatible": self._backend in {"tflite", "tensorflow.keras"},
                "settings": dict(self._settings),
                "last_raw_prediction": dict(self._last_raw),
                # last_mixed_command is kept for API compatibility with 0.10.3;
                # last_corrected_command is the clearer name for the additive
                # correction result before the safety limiter.
                "last_mixed_command": dict(self._last_mixed),
                "last_corrected_command": dict(self._last_mixed),
                "last_safe_command": dict(self._last_safe),
                "manual_correction": self._manual_correction_status_locked(),
                "manual_throttle": {"value": self._manual_throttle_value_locked(),
                                    "expired": self.manual_throttle_expired()},
                "last_motor_output": dict(self._last_motor),
                "last_actuator_fault": dict(self._last_actuator_fault) if self._last_actuator_fault else None,
                "last_prediction_at_utc": self._last_prediction_at,
                "last_inference_ms": float(self._last_inference_ms),
                "loop_hz": float(self._last_loop_hz),
                "performance": self.performance.snapshot(),
                "last_error": self._last_error,
                "last_error_code": self._last_error_code,
                "safety_layer": {
                    "between_ai_and_motors": True,
                    "max_throttle": self._settings.get("max_throttle"),
                    "max_steering": self._settings.get("max_steering"),
                    "output_mode": self._settings.get("output_mode"),
                    "manual_correction_enabled": bool(self._settings.get("manual_correction_enabled")),
                    "manual_mix_percent": self._settings.get("manual_mix_percent"),
                    "manual_correction_timeout_s": self._settings.get("manual_correction_timeout_s"),
                    "drive_requires_safety_ack": True,
                    "drive_requires_enable_motor_output": True,
                    "reverse_steering_policy": "same_sign",
                    "reverse_steering_note": "Option A: negative throttle keeps the same steering sign before motor mixing.",
                },
            }
            if wd_status and wd_status["state"] != "armed" and self._mode == "drive":
                data["last_motor_output"] = {"left": 0., "right": 0., "adapter_output_confirmed": True, "adapter_accepted_output": {"left":0., "right":0.}} if wd_status["neutral_confirmed"] is True else {"adapter_output_confirmed": False, "adapter_accepted_output": None}
        data.update(self.errors.status_fields(limit=5))
        return data

    @staticmethod
    def _module_available(module_name: str) -> bool:
        try:
            return importlib.util.find_spec(module_name) is not None
        except Exception:
            return False

    def runtime_diagnostics(self) -> dict[str, Any]:
        """Return import-level AI runtime support visible to the UI/status log.

        This does not load a model. It only tells the user whether this Python
        environment appears to have a runnable backend for each model family.
        PiSD_0_9_9 also returns copy/paste install guidance so a Pi that can see
        an uploaded .tflite file but cannot load it tells the user exactly how to
        install the missing runtime in the same Python environment.
        """
        tflite_runtime = self._module_available("tflite_runtime.interpreter")
        ai_edge_litert = self._module_available("ai_edge_litert.interpreter")
        tensorflow = self._module_available("tensorflow")
        tflite_ok = bool(tflite_runtime or ai_edge_litert or tensorflow)
        keras_ok = bool(tensorflow)
        install_commands = [
            "cd ~/PiDrive/PiSD",
            "python3 scripts/install_ai_runtime.py --runtime tflite-runtime",
            "python3 scripts/check_ai_runtime.py",
        ]
        fallback_commands = [
            "cd ~/PiDrive/PiSD",
            "python3 scripts/install_ai_runtime.py --runtime ai-edge-litert",
            "python3 scripts/check_ai_runtime.py",
        ]
        return {
            "tflite_runtime": bool(tflite_runtime),
            "ai_edge_litert": bool(ai_edge_litert),
            "tensorflow": bool(tensorflow),
            "tflite": tflite_ok,
            "keras": keras_ok,
            "python_executable": sys.executable,
            "install_script": "scripts/install_ai_runtime.py",
            "check_script": "scripts/check_ai_runtime.py",
            "recommended_runtime": "tflite-runtime",
            "fallback_runtime": "ai-edge-litert",
            "install_commands": install_commands,
            "fallback_install_commands": fallback_commands,
            "install_message": "TFLite runtime is missing in this Python environment. Install tflite-runtime on the Pi, restart PiSD, then load the model again." if not tflite_ok else "TFLite runtime is available.",
        }

    def list_models(self) -> dict[str, Any]:
        self.models_dir.mkdir(parents=True, exist_ok=True)
        models: list[dict[str, Any]] = []
        for path in sorted(self.models_dir.rglob("*")):
            if not path.is_file() or path.suffix.lower() not in MODEL_EXTENSIONS:
                continue
            try:
                stat = path.stat()
                models.append({
                    "id": str(path.relative_to(self.models_dir)).replace("\\", "/"),
                    "name": path.name,
                    "extension": path.suffix.lower(),
                    "bytes": int(stat.st_size),
                    "modified_at_utc": datetime.fromtimestamp(stat.st_mtime, timezone.utc).isoformat(),
                    "relative_path": str(path.relative_to(self.project_root)).replace("\\", "/"),
                })
            except OSError:
                continue
        return ok_payload("AI model list loaded.", models=models, supported_extensions=sorted(MODEL_EXTENSIONS), models_dir=str(self.models_dir))

    def upload_model(self, filename: Any, file_obj: Any, manifest_file_obj: Any | None = None) -> dict[str, Any]:
        """Store a model and optional signed-by-checksum metadata, without clobbering originals."""
        import json
        import os
        import uuid
        original = str(filename or "").strip()
        safe_name = self._safe_upload_filename(original)
        if not safe_name or Path(safe_name).suffix.lower() not in MODEL_EXTENSIONS:
            report = self._record_error(
                PiSDErrorCodes.AI_MODEL_LOAD_FAILED, "Uploaded model filename was unsafe or unsupported.",
                severity="warning", context={"filename": original})
            return report_payload(False, report, ai=self.status())
        self.models_dir.mkdir(parents=True, exist_ok=True)
        target = self._dedupe_upload_path(self.models_dir / safe_name)
        temp = self.models_dir / f".{uuid.uuid4().hex}.model-upload"
        staged_sidecar = None
        try:
            if target.exists():
                raise ValueError("A model with this name already exists.")
            with temp.open("wb") as handle:
                shutil.copyfileobj(file_obj, handle)
            if temp.stat().st_size == 0:
                raise ValueError("Uploaded model was empty.")
            if manifest_file_obj is not None:
                raw = manifest_file_obj.read(128 * 1024 + 1)
                if len(raw) > 128 * 1024:
                    raise ValueError("Model manifest exceeds size limit.")
                metadata = json.loads(raw.decode("utf-8"))
                validate_manifest(metadata, expected_kind="steering_control")
                if metadata["model_sha256"] != sha256_model(temp):
                    raise ValueError("Model manifest checksum differs from uploaded model.")
                staged_sidecar = self.models_dir / f".{uuid.uuid4().hex}.manifest-upload"
                staged_sidecar.write_bytes(raw)
                os.replace(staged_sidecar, manifest_path(target))
                staged_sidecar = None
            try:
                os.replace(temp, target)
            except BaseException:
                if manifest_file_obj is not None:
                    manifest_path(target).unlink(missing_ok=True)
                raise
            model_id = str(target.relative_to(self.models_dir)).replace("\\", "/")
            return ok_payload(
                "AI model uploaded." + (" Manifest verified." if manifest_file_obj is not None else
                                        " Legacy model without manifest; tensor preflight required at load."),
                model={
                    "id": model_id, "name": target.name, "extension": target.suffix.lower(),
                    "bytes": int(target.stat().st_size),
                    "relative_path": str(target.relative_to(self.project_root)).replace("\\", "/"),
                },
                models=self.list_models().get("models", []),
                supported_extensions=sorted(MODEL_EXTENSIONS),
                ai=self.status(),
            )
        except Exception as exc:
            report = self._record_error(
                PiSDErrorCodes.AI_MODEL_LOAD_FAILED,
                f"Failed to save uploaded AI model: {exc}",
                context={"filename": original, "target": str(target)}, exc=exc)
            return report_payload(False, report, ai=self.status())
        finally:
            temp.unlink(missing_ok=True)
            if staged_sidecar is not None:
                staged_sidecar.unlink(missing_ok=True)

    def delete_model(self, model_id: Any) -> dict[str, Any]:
        model_path, safe_id, report = self._resolve_model(model_id)
        if report is not None:
            return report_payload(False, report, ai=self.status())
        unloaded = False
        try:
            with self._lock:
                was_selected = safe_id == self._model_id
            if was_selected:
                self.stop(stop_motors=False)
            model_path.unlink()
            try:
                manifest_path(model_path).unlink(missing_ok=True)
            except OSError:
                pass
            if was_selected:
                with self._lock:
                    self._clear_loaded_model_locked()
                    self._settings["model_id"] = ""
                    unloaded = True
            return ok_payload(
                "AI model deleted.",
                deleted_model_id=safe_id,
                unloaded_selected_model=unloaded,
                models=self.list_models().get("models", []),
                ai=self.status(),
            )
        except Exception as exc:
            report = self._record_error(
                PiSDErrorCodes.AI_MODEL_LOAD_FAILED,
                f"Failed to delete AI model: {exc}",
                context={"model_id": safe_id, "path": str(model_path)},
                exc=exc,
            )
            return report_payload(False, report, ai=self.status())

    def load_model(self, model_id: Any) -> dict[str, Any]:
        model_path, safe_id, report = self._resolve_model(model_id)
        if report is not None:
            return report_payload(False, report, ai=self.status())
        with self._lock:
            if self._running or (self._thread and self._thread.is_alive()):
                report = self._record_error(
                    PiSDErrorCodes.AI_MODEL_LOAD_FAILED,
                    "Stop AI driving/preview before changing the active model.",
                    severity="warning",
                )
                return report_payload(False, report, ai=self.status())

        try:
            # Never alter the working interpreter, model ID or saved settings
            # until the candidate has passed all manifest and tensor checks.
            metadata, warning = inspect_manifest(model_path, expected_kind="steering_control")
            suffix = model_path.suffix.lower()
            if suffix == ".tflite":
                candidate = self._load_tflite(model_path)
            elif suffix in {".keras", ".h5"}:
                candidate = self._load_keras(model_path)
            else:
                raise ValueError(f"Unsupported AI inference model type: {suffix}.")
            if metadata is not None:
                inspect_manifest(model_path, expected_kind="steering_control",
                                 input_size=candidate["input_size"])
        except Exception as exc:
            report = self._record_error(
                PiSDErrorCodes.AI_MODEL_LOAD_FAILED,
                f"Model preflight failed (previous active model preserved): {exc}",
                context={"model_id": safe_id, "path": str(model_path)},
                exc=exc,
            )
            return report_payload(False, report, ai=self.status())

        with self._lock:
            # Stage complete. Atomically publish only on success.
            self.stop(stop_motors=False)
            self._model_id = safe_id
            self._model_path = model_path
            self._model = candidate["model"]
            self._input_details = candidate["input_details"]
            self._output_details = candidate["output_details"]
            self._output_names = candidate["output_names"]
            self._input_size = candidate["input_size"]
            self._input_dtype_name = candidate["input_dtype_name"]
            self._backend = candidate["backend"]
            self._backend_detail = candidate["backend_detail"]
            self._model_loaded = True
            self._model_ready = True
            self._active_manifest = metadata
            self._manifest_warning = warning
            self._settings["model_id"] = safe_id
            self._last_error = ""
            self._last_error_code = PiSDErrorCodes.OK
        return ok_payload("AI model loaded. " + warning, ai=self.status())

    def _ensure_model_ready_for_run(self) -> dict[str, Any] | None:
        with self._lock:
            if self._model_ready:
                return None
            candidate = str(self._model_id or self._settings.get("model_id", "") or "").strip()
        if candidate:
            result = self.load_model(candidate)
            if not result.get("ok"):
                return result
            return None
        report = self._record_error(
            PiSDErrorCodes.AI_MODEL_NOT_LOADED,
            "No runnable AI model is loaded. Select a model and click Load model first.",
            severity="warning",
            context={"runtime_support": self.runtime_diagnostics()},
        )
        return report_payload(False, report, ai=self.status())

    def _manual_throttle_value_locked(self):
        if self._manual_throttle_deadline <= time.monotonic():
            return 0.0
        return self._manual_throttle

    def manual_throttle_expired(self):
        """Called by the existing independent authority watchdog, not inference."""
        with self._lock:
            return bool(self._drive_output_enabled and
                        self._settings.get("output_mode") == "steering_manual_throttle" and
                        self._manual_throttle != 0 and
                        time.monotonic() >= self._manual_throttle_deadline)

    def set_manual_throttle(self, value, motor_service):
        """Only admitted by the fenced emulator route. Input is a forward fraction."""
        if getattr(motor_service, "requested_hardware", False) or getattr(motor_service, "hardware_enabled", False):
            return {"ok": False, "message": "Physical manual throttle is not authorized."}
        if type(value) not in (int, float) or not math.isfinite(value) or not 0 <= value <= 1:
            return {"ok": False, "message": "Manual throttle must be a finite forward fraction from 0 to 1."}
        with self._lock:
            watchdog = self._qualification_watchdog
            isolated_manual = (self._qualify_unified_ai_watchdog and watchdog is not None
                               and watchdog.manual_profile)
            if (not self._running or not self._drive_output_enabled or self._mode != "drive"
                    or self._stop_event.is_set() or self._camera_frame_fault_latched
                    or self._settings.get("output_mode") != "steering_manual_throttle"
                    or self.manual_throttle_expired()
                    or ((self._qualify_ai_watchdog or getattr(motor_service, "_qualification_session", None) is not None)
                        and not isolated_manual)
                    or self._drive_motor_generation is None
                    or self._drive_motor_generation != self._motor_generation(motor_service)):
                return {"ok": False, "message": "Fresh AI drive session required."}
            scaled = float(value) * self._settings["max_throttle"]
            timeout_s = min(float(self._settings["command_timeout_s"]), float(motor_service.manual_command_timeout_s))
            if isolated_manual:
                try:
                    generation, deadline_ns = watchdog.set_manual_input(
                        self._drive_motor_generation, value=scaled, timeout_ns=int(timeout_s * 1_000_000_000))
                except Exception as exc:
                    watchdog.close()
                    self._drive_output_enabled = False
                    self._stop_event.set()
                    self._manual_throttle = self._manual_throttle_deadline = 0.0
                    state = motor_service.status()
                    return {"ok": False, "message": f"Isolated manual watchdog refused input: {exc}",
                            "neutral_unconfirmed": state.get("adapter_output_confirmed") is not True,
                            "watchdog_revoked": True}
                self._drive_motor_generation = generation
                self._manual_throttle = scaled
                self._manual_throttle_deadline = deadline_ns / 1_000_000_000 if deadline_ns is not None else 0.0
                if scaled == 0 or watchdog.manual_waiting_for_fresh():
                    self._last_motor = {"left": 0.0, "right": 0.0}
                    self._last_safe = {"steering": 0.0, "throttle": 0.0}
                return {"ok": True, "manual_throttle": scaled}
            self._manual_throttle = scaled
            # Bound by both existing watchdog configuration values.
            self._manual_throttle_deadline = time.monotonic() + timeout_s
            if self._manual_throttle == 0:
                self._manual_throttle_deadline = 0.0
                confirmed, next_generation = motor_service.neutralize_ai_generation(self._drive_motor_generation)
                if confirmed is not True:
                    self._drive_output_enabled = False
                    self._stop_event.set()
                    if confirmed is None:
                        return {"ok": False, "message": "AI output ownership superseded; fresh session required."}
                    self._remember_actuator_fault(motor_service)
                    return {"ok": False, "message": "Neutral output unconfirmed; STOP required.", "neutral_unconfirmed": True}
                self._drive_motor_generation = next_generation
                self._last_motor = {"left": 0.0, "right": 0.0}
                self._last_safe = {"steering": 0.0, "throttle": 0.0}
            return {"ok": True, "manual_throttle": self._manual_throttle}

    def clear_manual_correction(self) -> None:
        """Discard transient input without modifying persisted AI settings."""
        with self._lock:
            self._manual_correction = {"steering": 0.0, "throttle": 0.0, "source": "idle", "updated_at_utc": ""}
            self._manual_correction_at = 0.0
            self._manual_throttle = self._manual_throttle_deadline = 0.0

    def set_manual_correction(self, steering: Any = 0.0, throttle: Any = 0.0, *, source: Any = "ai-correction") -> dict[str, Any]:
        """Update the live manual-correction vector used by AI Mode.

        This does not drive the motors directly.  The manual values are treated
        as additive corrections to the model output inside ``predict_once()``:
        ``corrected = ai + manual * correction_percent``.  The normal AI safety
        limiter and motor service receive that corrected command.
        """
        safe_steering = clamp_float(steering, -1.0, 1.0, 0.0)
        safe_throttle = clamp_float(throttle, -1.0, 1.0, 0.0)
        clean_source = str(source or "ai-correction")[:80]
        with self._lock:
            self._manual_correction = {
                "steering": float(safe_steering),
                "throttle": float(safe_throttle),
                "source": clean_source,
                "updated_at_utc": _utc_now(),
            }
            self._manual_correction_at = time.monotonic()
        status = self.status()
        return ok_payload("AI manual correction updated.", manual_correction=status.get("manual_correction", {}), ai=status)

    def _mix_manual_correction(self, model_steering: Any, model_throttle: Any) -> dict[str, Any]:
        with self._lock:
            settings = dict(self._settings)
            manual = self._manual_correction_status_locked()
        model_s = clamp_float(model_steering, -1.0, 1.0, 0.0)
        if settings.get("output_mode") == "steering_manual_throttle":
            with self._lock:
                manual_value = self._manual_throttle_value_locked()
            return {"steering": model_s, "throttle": manual_value, "manual_weight": 0.0, "correction_gain": 0.0, "manual_active": manual_value != 0}
        model_t = clamp_float(model_throttle, -1.0, 1.0, 0.0)
        correction_gain = clamp_float(settings.get("manual_mix_percent", 50.0), 0.0, 100.0, 50.0) / 100.0 if manual.get("active") else 0.0
        manual_s = clamp_float(manual.get("steering", 0.0), -1.0, 1.0, 0.0)
        manual_t = clamp_float(manual.get("throttle", 0.0), -1.0, 1.0, 0.0)
        corrected_s = model_s + (manual_s * correction_gain)
        corrected_t = model_t + (manual_t * correction_gain)
        return {
            "steering": float(clamp_float(corrected_s, -1.0, 1.0, 0.0)),
            "throttle": float(clamp_float(corrected_t, -1.0, 1.0, 0.0)),
            # Keep manual_weight for existing UI/status compatibility; it is now
            # the additive correction gain, not a replacement-blend weight.
            "manual_weight": float(correction_gain),
            "correction_gain": float(correction_gain),
            "manual_active": bool(manual.get("active")),
        }

    def start(self, camera_service: Any, motor_service: Any, *, mode: Any = "preview", safety_ack: Any = False, enable_motor_output: Any = False, commit_guard=None, allow_manual_throttle=False, unified_drive=False) -> dict[str, Any]:
        with self._lock:
            if self._camera_frame_fault_latched:
                report = self._record_error(PiSDErrorCodes.AI_UNARMED, "AI camera fault is latched; stop and explicitly rearm before starting.", severity="warning")
                return report_payload(False, report, ai=self.status())
        requested_mode = str(mode or "preview").strip().lower()
        if requested_mode not in {"preview", "drive"}:
            requested_mode = "preview"
        if requested_mode == "drive":
            if safety_ack is not True:
                report = self._record_error(PiSDErrorCodes.AI_UNARMED, "AI drive refused because the safety acknowledgement was not checked.", severity="warning")
                return report_payload(False, report, ai=self.status())
            if motor_service.hardware_enabled and enable_motor_output is not True:
                report = self._record_error(PiSDErrorCodes.AI_UNARMED, "AI drive refused because motor output was not enabled.", severity="warning")
                return report_payload(False, report, ai=self.status())
        if requested_mode == "drive" and getattr(motor_service, "output_inhibited", lambda: False)() is True:
            return {"ok": False, "message": "Actuator output inhibited; recovery pending.", "ai": self.status()}
        if requested_mode == "drive" and self._qualify_ai_watchdog:
            if (enable_motor_output is not True or self._settings.get("update_hz") != 20.
                    or not getattr(motor_service,"_qualification_watchdog_required",False)
                    or motor_service.requested_hardware or motor_service.hardware_enabled):
                return {"ok":False,"message":"D02 requires acknowledged isolated 20 Hz simulation.","ai":self.status()}
        # Reject invalid acknowledgement before model preparation; repeat the
        # hardware-dependent check at the guarded commit in case mode changed.
        load_result = self._ensure_model_ready_for_run()
        if load_result is not None:
            return load_result
        with (commit_guard() if commit_guard else nullcontext(True)) as permitted:
            if not permitted:
                return {"ok": False, "message": "AI start authority revoked; fresh start required.", "ai": self.status()}
            with self._lock:
                if self._visual_prediction_active:
                    return {"ok": False, "message": "Manual visual inference busy; retry AI start explicitly.", "ai": self.status()}
                if self._camera_frame_fault_latched:
                    return {"ok": False, "message": "Camera fault latched; explicit rearm required.", "ai": self.status()}
                if not self._model_ready:
                    report = self._record_error(PiSDErrorCodes.AI_MODEL_NOT_LOADED, "AI mode cannot start because no runnable model is loaded.", severity="warning", context={"runtime_support": self.runtime_diagnostics()})
                    return report_payload(False, report, ai=self.status())
                if self._thread and self._thread.is_alive():
                    report = self._record_error(PiSDErrorCodes.AI_RUNTIME_FAILED, "AI mode is already running.", severity="warning")
                    return report_payload(False, report, ai=self.status())
                if requested_mode == "drive":
                    if self._settings.get("output_mode") == "steering_manual_throttle":
                        if (not allow_manual_throttle or getattr(motor_service, "requested_hardware", False)
                                or getattr(motor_service, "hardware_enabled", False)):
                            return {"ok": False, "message": "Manual throttle drive is restricted to the V17 emulator candidate.", "ai": self.status()}
                        if (self._qualify_ai_watchdog or getattr(motor_service, "_qualification_session", None) is not None):
                            if not (self._qualify_unified_ai_watchdog and self._qualify_ai_watchdog
                                    and unified_drive and getattr(motor_service, "_qualification_watchdog_required", False)
                                    and getattr(motor_service, "_qualification_session", None) is not None):
                                return {"ok": False, "message": "Manual throttle is outside the isolated D01/D02 qualification profile.", "ai": self.status()}
                    if safety_ack is not True:
                        report = self._record_error(PiSDErrorCodes.AI_UNARMED, "AI drive refused because the safety acknowledgement was not checked.", severity="warning")
                        return report_payload(False, report, ai=self.status())
                    if motor_service.hardware_enabled and enable_motor_output is not True:
                        report = self._record_error(PiSDErrorCodes.AI_UNARMED, "AI drive refused because motor output was not enabled.", severity="warning")
                        return report_payload(False, report, ai=self.status())
                if requested_mode == "drive" and getattr(motor_service, "output_inhibited", lambda: False)() is True:
                    return {"ok": False, "message": "Actuator output inhibited; recovery pending.", "ai": self.status()}
                try:
                    camera_service.start()
                except Exception:
                    pass
                drive_generation = self._motor_generation(motor_service) if requested_mode == "drive" else None
                watchdog = None
                if requested_mode == "drive" and self._qualify_ai_watchdog:
                    if self._settings.get("update_hz") != 20. or enable_motor_output is not True:
                        return {"ok":False,"message":"D02 qualification profile changed; fresh start required.","ai":self.status()}
                    key = object()
                    try:
                        with motor_service._lock:
                            drive_generation = motor_service._qualification_begin_ai(watchdog_key=key)
                            watchdog = ProvisionalAIProgressWatchdog(
                                motor_service, test_budget_ns=200_000_000, qualification_key=key,
                                manual_profile=(self._qualify_unified_ai_watchdog
                                                and self._settings.get("output_mode") == "steering_manual_throttle"))
                            watchdog.begin_test_session(worker=True)
                    except Exception as exc:
                        if drive_generation is not None:
                            motor_service._qualification_watchdog_stop(drive_generation,key)
                        return {"ok":False,"message":f"D02 arm refused: {exc}","ai":self.status()}
                    self._qualification_watchdog = watchdog
                    self._qualification_watchdog_sequence += 1
                elif requested_mode == "drive" and getattr(motor_service, "_qualification_session", None) is not None:
                    try:
                        drive_generation = motor_service._qualification_begin_ai()
                    except Exception as exc:
                        return {"ok": False, "message": f"Scoped AI start refused: {exc}", "ai": self.status()}
                self._stop_event.clear()
                self._manual_throttle = self._manual_throttle_deadline = 0.0
                self._mode = requested_mode
                self._drive_output_enabled = bool(requested_mode == "drive")
                self._drive_motor_generation = drive_generation
                self._loop_consecutive_failures = 0
                self._last_fresh_frame_seq = 0
                self._last_fresh_frame_monotonic = None
                # U28: do not clear a previously latched camera fault on start/stop.
                self._last_prediction_at = ""
                self._last_inference_frame_seq = 0
                self._running = True
                self._thread = threading.Thread(
                    target=self._run_loop,
                    args=(camera_service, motor_service),
                    **({"kwargs": {"unified_drive": True}} if unified_drive and requested_mode == "drive" else {}),
                    name="PiSDAIDriveThread",
                    daemon=True,
                )
                try:
                    self._thread.start()
                    if unified_drive and requested_mode == "drive":
                        self._unified_start_sequence += 1
                except Exception:
                    if watchdog is not None:
                        watchdog.close()
                        self._running = self._drive_output_enabled = False
                        self._mode = "idle"
                        self._thread = None
                    raise
        return ok_payload("AI mode started.", ai=self.status())

    def keep_preview_for_manual_override(self, motor_service: Any | None = None, *, stop_motors: bool = False, reason: Any = "manual_override") -> dict[str, Any]:
        """Disable AI motor output while keeping an active preview loop alive.

        Full Manual mode inside the AI page should not shut down the model
        preview.  The preview loop can continue updating raw/corrected/safe AI
        commands for the overlay and recording labels while manual commands own
        the physical motor output.
        """
        clean_reason = str(reason or "manual_override")[:80]
        with self._lock:
            was_running = bool(self._running and self._thread and self._thread.is_alive())
            was_drive = bool(was_running and self._mode == "drive")
            # Normal manual command updates must not invalidate independent
            # visual inference. Actual STOP, authority revocation or an
            # AI-drive takeover does invalidate it.
            if was_drive or clean_reason in {"control_stop", "v17_authority_revoke"}:
                self._visual_prediction_epoch += 1
            watchdog = self._qualification_watchdog if was_drive or self._drive_output_enabled else None
            if was_drive or self._drive_output_enabled:
                self._manual_throttle = self._manual_throttle_deadline = 0.0
                self._mode = "preview"
                self._drive_output_enabled = False
            if clean_reason == "v17_authority_revoke":
                self.clear_manual_correction()
        if watchdog is not None:
            watchdog.close()
            self._stop_event.set()
        if stop_motors and motor_service is not None and was_drive:
            try:
                if motor_service.stop() is False:
                    raise RuntimeError("Motor adapter did not confirm zero output.")
                with self._lock:
                    self._last_motor = {"left": 0.0, "right": 0.0}
            except Exception as exc:
                report = self._record_error(PiSDErrorCodes.AI_RUNTIME_FAILED, f"AI manual override could not stop motors: {exc}", exc=exc)
                return report_payload(False, report, ai=self.status())
        message = "AI drive output changed to preview for manual override." if was_drive else "AI preview state kept for manual override."
        return ok_payload(message, ai=self.status(), manual_override={"reason": clean_reason, "was_running": was_running, "was_drive": was_drive, "preview_kept": was_running})

    def stop(self, motor_service: Any | None = None, *, stop_motors: bool = True) -> dict[str, Any]:
        with self._lock:
            self._visual_prediction_epoch += 1
            thread = self._thread
            watchdog = self._qualification_watchdog
            self._manual_throttle = self._manual_throttle_deadline = 0.0
            self._stop_event.set()
        if watchdog is not None:
            watchdog.close()
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=2.0)
            if thread.is_alive():
                # Do not drop the worker reference: explicit rearm must still see
                # a live inference thread and refuse to re-enable motion.
                if stop_motors and motor_service is not None:
                    try:
                        motor_service.stop()
                    except Exception:
                        pass
                report = self._record_error(
                    PiSDErrorCodes.AI_RUNTIME_FAILED,
                    "AI stop timed out; worker may still be active and safety rearm is blocked.",
                )
                return report_payload(False, report, ai=self.status())
        with self._lock:
            self._running = False
            self._thread = None
            self._mode = "idle"
            self._drive_output_enabled = False
            self._loop_consecutive_failures = 0
            self._last_raw = {"steering": 0.0, "throttle": 0.0}
            self._last_mixed = {"steering": 0.0, "throttle": 0.0}
            self._last_safe = {"steering": 0.0, "throttle": 0.0}
            self._last_loop_hz = 0.0
            self._last_prediction_reused = False
            self._prediction_reuse_count = 0
            self._last_fresh_frame_seq = 0
            self._last_fresh_frame_monotonic = None
            # STOP clears transient state, not the fault latch. Only checked rearm clears it.
            self._last_prediction_at = ""
            self._last_inference_frame_seq = 0
        if stop_motors and motor_service is not None:
            try:
                if motor_service.stop() is False:
                    raise RuntimeError("Motor adapter did not confirm zero output.")
                with self._lock:
                    self._last_motor = {"left": 0.0, "right": 0.0}
            except Exception as exc:
                self._remember_actuator_fault(motor_service)
                with self._lock:
                    self._last_motor.update(adapter_output_confirmed=False, adapter_accepted_output=None)
                report = self._record_error(PiSDErrorCodes.AI_RUNTIME_FAILED, f"AI stop could not stop motors: {exc}", exc=exc)
                return report_payload(False, report, ai=self.status())
        return ok_payload("AI mode stopped.", ai=self.status())

    def _assert_fresh_frame_seq(self, frame_seq: int, *, now_monotonic: float | None = None) -> None:
        """Reject a camera buffer that has stopped advancing beyond the configured timeout.

        Frame sequence zero/unknown is accepted only during the initial grace
        period; it cannot keep an AI motor command alive indefinitely.
        """
        seq = int(frame_seq or 0)
        now = time.monotonic() if now_monotonic is None else float(now_monotonic)
        with self._lock:
            if self._camera_frame_fault_latched:
                raise RuntimeError("Camera stale-frame safety latch is active; explicitly rearm after camera recovery.")
            previous_at = self._last_fresh_frame_monotonic
            if previous_at is None or (seq > 0 and seq != self._last_fresh_frame_seq):
                self._last_fresh_frame_seq = seq
                self._last_fresh_frame_monotonic = now
                return
            age_s = max(0.0, now - previous_at)
            timeout_s = float(self._settings.get("command_timeout_s", 0.75))
            if age_s > timeout_s:
                self._camera_frame_fault_latched = True
                raise RuntimeError(
                    f"Camera frame is stale for {age_s:.2f}s (limit {timeout_s:.2f}s, seq={seq})."
                )

    def manual_visual_prediction(self, camera_service: Any) -> dict[str, Any]:
        """One-shot diagnostic only. No model load, camera start, AI command
        history, correction, safety smoothing, lease, or motor writes.
        Do not hold the state or authority lock across inference."""
        if not self._inference_lock.acquire(blocking=False):
            return {"ok": False, "message": "Inference busy; retry explicitly."}
        try:
            with self._lock:
                if not self._model_ready or self._running or (self._thread and self._thread.is_alive()) or self._camera_frame_fault_latched:
                    return {"ok": False, "message": "A loaded idle AI model and healthy camera are required."}
                snapshot = self._inference_snapshot()
                model_id = self._model_id
                self._visual_prediction_active = True
                epoch = self._visual_prediction_epoch
            if not camera_service.running:
                return {"ok": False, "message": "Start the live camera first."}
            _, previous_seq, _, _ = camera_service.get_jpeg_frame_info()
            frame, seq, at, _ = camera_service.wait_for_jpeg_frame(last_seq=previous_seq, timeout=.75)
            if not camera_service.running or not frame or seq <= 0 or seq == previous_seq:
                return {"ok": False, "message": "No fresh camera frame; prediction hidden."}
            started = time.monotonic()
            steering, throttle = self._predict_snapshot(frame, snapshot)
            if not all(math.isfinite(v) and -1 <= v <= 1 for v in (steering, throttle)):
                return {"ok": False, "message": "Invalid model prediction."}
            with self._lock:
                if self._visual_prediction_epoch != epoch or self._model is not snapshot[0] or self._model_id != model_id or self._running or (self._thread and self._thread.is_alive()) or self._camera_frame_fault_latched:
                    return {"ok": False, "message": "AI state changed; prediction discarded."}
            if not camera_service.running or time.monotonic()-started > .75:
                return {"ok": False, "message": "Prediction no longer fresh."}
            return {"ok": True, "raw_prediction": {"steering": float(steering), "throttle": float(throttle)},
                    "source_frame_seq": int(seq), "source_frame_at": at, "model_id": model_id,
                    "visual_only": True, "manual_visual_epoch": epoch}
        except Exception:
            return {"ok": False, "message": "Visual prediction failed; retry explicitly."}
        finally:
            with self._lock:
                self._visual_prediction_active = False
            self._inference_lock.release()

    @staticmethod
    def _motor_generation(motor_service):
        value = getattr(motor_service, "output_generation", lambda: None)()
        return value if type(value) is int else None

    @staticmethod
    def _stop_owned_output(motor_service, generation):
        if generation is not None:
            return motor_service.stop_if_generation(generation)
        if AIDriveService._motor_generation(motor_service) is not None:
            return None  # no acquired generation, no authority to stop a newer owner
        return motor_service.stop()  # compatible isolated legacy test doubles

    def _remember_actuator_fault(self, motor_service):
        # Diagnostics are optional on legacy adapters and must never mask
        # the original STOP/prediction failure, even if status itself raises.
        try:
            status = motor_service.status()
            if not isinstance(status, dict):
                raise TypeError("Motor status is not an object.")
        except Exception:
            status = {"adapter_output_confirmed": False,
                      "adapter_accepted_output": None, "physical_readback": None,
                      "diagnostics_unavailable": True}
        if (status.get("actuator_fault_latched") is True or status.get("neutral_unconfirmed") is True
                or status.get("diagnostics_unavailable") is True):
            with self._lock:
                self._last_actuator_fault = {
                    key: status.get(key) for key in (
                        "actuator_fault_latched", "neutral_unconfirmed",
                        "adapter_output_confirmed", "adapter_accepted_output",
                        "physical_readback", "actuator_fault_generation",
                        "output_generation", "last_error", "last_error_code", "diagnostics_unavailable")
                }
        return status

    def predict_once(self, camera_service: Any, motor_service: Any | None = None, *, drive: bool = False) -> dict[str, Any]:
        expected_generation = None
        committed_generation = None
        watchdog = None
        inference_started_ns = inference_finished_ns = None
        if not drive and self._qualify_ai_watchdog:
            with self._lock:
                if self._drive_output_enabled:
                    return {"ok":False,"message":"Independent preview cannot alter active D02 inference history.","ai":self.status()}
        if drive and motor_service is not None:
            with self._lock:
                watchdog = self._qualification_watchdog
                expected_generation = self._drive_motor_generation
                if expected_generation is None:
                    expected_generation = self._motor_generation(motor_service)
        load_result = self._ensure_model_ready_for_run()
        if load_result is not None:
            if watchdog is not None:
                watchdog.close()
                self._stop_event.set()
            return load_result
        try:
            frame, frame_seq, _frame_at, _byte_count = self._get_frame_info(camera_service)
            self._assert_fresh_frame_seq(frame_seq)
            with self._lock:
                previous_inference_seq = int(self._last_inference_frame_seq)
                have_previous_prediction = bool(self._last_prediction_at)
                previous_raw = dict(self._last_raw)

            prediction_reused = bool(have_previous_prediction and frame_seq and int(frame_seq) == previous_inference_seq)
            if prediction_reused:
                raw_steering = clamp_float(previous_raw.get("steering", 0.0), -1.0, 1.0, 0.0)
                raw_throttle = clamp_float(previous_raw.get("throttle", 0.0), -1.0, 1.0, 0.0)
                inference_ms = 0.0
            else:
                started = time.perf_counter()
                if watchdog is not None:
                    inference_started_ns = time.monotonic_ns()
                raw_steering, raw_throttle = self._predict_from_jpeg(frame)
                if watchdog is not None:
                    inference_finished_ns = time.monotonic_ns()
                inference_ms = (time.perf_counter() - started) * 1000.0
                self.performance.observe_ms("inference", inference_ms)

            post_started = self.performance.start()
            mixed = self._mix_manual_correction(raw_steering, raw_throttle)
            safe = self.apply_safety(mixed["steering"], mixed["throttle"])
            self.performance.observe_elapsed("postprocess", post_started)
            left = right = 0.0
            left_intended = right_intended = 0.0
            if drive and motor_service is not None:
                # Manual override can happen while inference is running.  Re-check
                # the drive gate immediately before touching motors so an active
                # preview loop cannot win a race against manual pad ownership.
                # The permission check and actuator commit must share one
                # critical section. Otherwise override/STOP can revoke output
                # after the check but before the stale inference writes.
                with self._lock:
                    drive_allowed = bool(
                        self._running and self._mode == "drive" and self._drive_output_enabled
                        and not self._stop_event.is_set() and not self._camera_frame_fault_latched
                    )
                    if self._qualify_ai_watchdog and (not drive_allowed or watchdog is None or watchdog is not self._qualification_watchdog):
                        raise ProgressRejected("D02 drive session no longer authorizes inference.")
                    if drive_allowed and self._settings.get("output_mode") == "steering_manual_throttle":
                        # A release advances the owned generation. Discard any
                        # held inference from before release, even after a fresh press.
                        if expected_generation != self._drive_motor_generation:
                            return ok_payload("AI prediction superseded by neutral release.", prediction_discarded=True, ai=self.status())
                        # Re-evaluate after inference, inside the actuator commit
                        # lock: a release or timeout cannot be replayed by a late sample.
                        isolated_manual = watchdog is not None and watchdog.manual_profile
                        if self.manual_throttle_expired():
                            self._drive_output_enabled = False
                            self._stop_event.set()
                            if isolated_manual:
                                watchdog.close()
                            elif self._stop_owned_output(motor_service, expected_generation) is False:
                                raise RuntimeError("Manual throttle expiry neutral unconfirmed.")
                            drive_allowed = False
                        mixed = self._mix_manual_correction(raw_steering, raw_throttle)
                        safe = self.apply_safety(raw_steering, raw_throttle)
                        if isolated_manual and prediction_reused and watchdog.manual_waiting_for_fresh():
                            safe = {"steering": 0.0, "throttle": 0.0}
                        if safe["throttle"] == 0 and not isolated_manual:
                            drive_allowed = False  # ordinary profile: no zero-throttle pivot
                        # In the isolated profile only, fresh neutral commits
                        # qualify inference progress even with no held input.
                        # The watchdog rejects any zero-throttle steering.
                    if drive_allowed:
                        motor_started = self.performance.start()
                        if watchdog is not None:
                            left, right, committed_generation, motor_status = watchdog.commit(
                                generation=expected_generation, frame_seq=int(frame_seq or 0),
                                steering=safe["steering"], throttle=safe["throttle"], reused=prediction_reused,
                                inference_started_ns=inference_started_ns, inference_finished_ns=inference_finished_ns)
                            self._drive_motor_generation = committed_generation
                            expected_generation = committed_generation
                        elif expected_generation is not None:
                            left, right, committed_generation, motor_status = motor_service.commit_ai_generation(
                                expected_generation, steering=safe["steering"], throttle=safe["throttle"])
                            self._drive_motor_generation = committed_generation
                            expected_generation = committed_generation
                        else:
                            left, right = motor_service.update(steering=safe["steering"], throttle=safe["throttle"], control_source="ai")
                            motor_status = motor_service.status()
                        self.performance.observe_elapsed("motor_apply", motor_started)
                        left_intended = float(motor_status.get("last_intended_left", left) or 0.0)
                        right_intended = float(motor_status.get("last_intended_right", right) or 0.0)
            with self._lock:
                # A zero release/STOP may have acquired the lock after motor
                # commit and before this diagnostic publication. Do not
                # republish stale nonzero safe output as the latest command.
                if self._settings.get("output_mode") == "steering_manual_throttle" and (
                        not self._drive_output_enabled or self._manual_throttle_value_locked() == 0
                        or (watchdog is not None and watchdog.manual_profile and
                            (watchdog.manual_waiting_for_fresh()
                             or (committed_generation is not None and committed_generation != self._drive_motor_generation)))):
                    safe = {"steering": 0.0, "throttle": 0.0}
                    left = right = left_intended = right_intended = 0.0
                self._last_raw = {"steering": float(raw_steering), "throttle": float(raw_throttle)}
                self._last_mixed = {"steering": float(mixed["steering"]), "throttle": float(mixed["throttle"]), "manual_weight": float(mixed.get("manual_weight", 0.0)), "correction_gain": float(mixed.get("correction_gain", mixed.get("manual_weight", 0.0))), "manual_active": bool(mixed.get("manual_active", False))}
                self._last_safe = {"steering": float(safe["steering"]), "throttle": float(safe["throttle"])}
                self._last_motor = {"left": float(left_intended), "right": float(right_intended), "left_hardware": float(left), "right_hardware": float(right)}
                self._last_prediction_at = _utc_now()
                self._last_inference_ms = float(inference_ms)
                self._last_prediction_reused = bool(prediction_reused)
                if prediction_reused:
                    self.performance.count("reused_predictions")
                    self._prediction_reuse_count += 1
                else:
                    self._last_inference_frame_seq = int(frame_seq or 0)
                    self._prediction_reuse_count = 0
                self._last_error = ""
                self._last_error_code = PiSDErrorCodes.OK
            message = "AI prediction reused latest result." if prediction_reused else "AI prediction completed."
            return ok_payload(message, raw_prediction=self._last_raw, corrected_command=self._last_mixed, mixed_command=self._last_mixed, safe_command=self._last_safe, motor_output=self._last_motor, prediction_reused=prediction_reused, motor_generation=committed_generation, ai=self.status())
        except Exception as exc:
            actuator_status = None
            self.performance.count("inference_failures")
            if self._camera_frame_fault_latched:
                self.performance.count("stale_frames")
            report = self._record_error(PiSDErrorCodes.AI_INFERENCE_FAILED, f"AI prediction failed: {exc}", exc=exc)
            if drive and motor_service is not None:
                if watchdog is not None:
                    watchdog.close()
                    with self._lock:
                        self._drive_output_enabled = False
                        self._stop_event.set()
                elif not isinstance(exc, StaleOutputGeneration):
                    try:
                        self._stop_owned_output(motor_service, expected_generation)
                    except Exception:
                        pass
                actuator_status = self._remember_actuator_fault(motor_service)
                if isinstance(exc, StaleOutputGeneration) or getattr(motor_service, "output_inhibited", lambda: False)() is True:
                    with self._lock:
                        self._drive_output_enabled = False
                        self._stop_event.set()
            # A failed or stale camera sample must never remain available as
            # the "latest" AI command to manual-assist or recording consumers.
            with self._lock:
                self._last_raw = {"steering": 0.0, "throttle": 0.0}
                self._last_mixed = {"steering": 0.0, "throttle": 0.0}
                self._last_safe = {"steering": 0.0, "throttle": 0.0}
                self._last_motor = {"left": 0.0, "right": 0.0}
                if actuator_status and actuator_status.get("adapter_output_confirmed") is False:
                    self._last_motor.update(adapter_output_confirmed=False, adapter_accepted_output=None)
                self._last_prediction_at = ""
                self._last_inference_frame_seq = 0
                self._last_prediction_reused = False
                self._prediction_reuse_count = 0
            return report_payload(False, report, ai=self.status())

    def apply_safety(self, raw_steering: Any, raw_throttle: Any) -> dict[str, float]:
        with self._lock:
            settings = dict(self._settings)
            previous = dict(self._last_safe)
            manual_throttle = self._manual_throttle_value_locked()
        steering = clamp_float(raw_steering, -1.0, 1.0, 0.0)
        throttle = clamp_float(raw_throttle, -1.0, 1.0, 0.0)
        max_steering = clamp_float(settings.get("max_steering", 0.70), 0.0, 1.0, 0.70)
        max_throttle = clamp_float(settings.get("max_throttle", 0.22), 0.0, 1.0, 0.22)
        fixed_throttle = clamp_float(settings.get("fixed_throttle", 0.16), 0.0, 1.0, 0.16)
        manual_mode = settings.get("output_mode") == "steering_manual_throttle"
        if manual_mode:
            throttle = manual_throttle
            if throttle == 0:
                return {"steering": 0.0, "throttle": 0.0}
        if settings.get("output_mode") == "steering_only":
            # Fixed-throttle mode should keep moving straight; do not stop just because steering is near zero.
            throttle = fixed_throttle
        steering = max(-max_steering, min(max_steering, steering))
        throttle = max(-max_throttle, min(max_throttle, throttle))
        # PiSD_0_5_5 Option A: do not invert steering when throttle is negative.
        # MotorService and the preview overlay both receive the same steering sign.
        steer_alpha = clamp_float(settings.get("steering_smoothing", 0.35), 0.0, 1.0, 0.35)
        throttle_alpha = clamp_float(settings.get("throttle_smoothing", 0.25), 0.0, 1.0, 0.25)
        steering = previous.get("steering", 0.0) + (steering - previous.get("steering", 0.0)) * (1.0 - steer_alpha)
        if not manual_mode:
            throttle = previous.get("throttle", 0.0) + (throttle - previous.get("throttle", 0.0)) * (1.0 - throttle_alpha)
        return {"steering": float(max(-max_steering, min(max_steering, steering))), "throttle": float(max(-max_throttle, min(max_throttle, throttle)))}

    def close(self) -> None:
        try:
            self.stop(stop_motors=False)
        except Exception:
            pass

    def _clear_loaded_model_locked(self) -> None:
        self._model_id = ""
        self._model_path = None
        self._model = None
        self._input_details = None
        self._output_details = None
        self._output_names = []
        self._backend = "none"
        self._backend_detail = ""
        self._model_loaded = False
        self._model_ready = False
        self._active_manifest = None
        self._manifest_warning = "No model loaded."
        self._last_raw = {"steering": 0.0, "throttle": 0.0}
        self._last_mixed = {"steering": 0.0, "throttle": 0.0}
        self._last_safe = {"steering": 0.0, "throttle": 0.0}
        self._last_motor = {"left": 0.0, "right": 0.0}
        self._manual_correction = {"steering": 0.0, "throttle": 0.0, "source": "idle", "updated_at_utc": ""}
        self._manual_correction_at = 0.0

    @staticmethod
    def _safe_upload_filename(filename: str) -> str:
        name = Path(str(filename or "").replace("\\", "/")).name.strip()
        if not name:
            return ""
        stem = Path(name).stem
        suffix = Path(name).suffix.lower()
        safe_stem = re.sub(r"[^A-Za-z0-9._-]+", "_", stem).strip("._-")
        if not safe_stem or suffix not in MODEL_EXTENSIONS:
            return ""
        return f"{safe_stem}{suffix}"

    @staticmethod
    def _dedupe_upload_path(path: Path) -> Path:
        if not path.exists():
            return path
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        candidate = path.with_name(f"{path.stem}_{stamp}{path.suffix}")
        counter = 2
        while candidate.exists():
            candidate = path.with_name(f"{path.stem}_{stamp}_{counter}{path.suffix}")
            counter += 1
        return candidate

    def _resolve_model(self, model_id: Any) -> tuple[Path, str, ErrorReport | None]:
        raw = str(model_id or "").strip().replace("\\", "/")
        if not raw or raw.startswith("/") or ".." in Path(raw).parts:
            report = self._record_error(PiSDErrorCodes.AI_MODEL_NOT_FOUND, "AI model id was missing or unsafe.", severity="warning", context={"model_id": raw})
            return self.models_dir, raw, report
        path = (self.models_dir / raw).resolve()
        root = self.models_dir.resolve()
        try:
            safe_id = str(path.relative_to(root)).replace("\\", "/")
        except ValueError:
            report = self._record_error(PiSDErrorCodes.AI_MODEL_NOT_FOUND, "AI model path escaped the models folder.", severity="warning", context={"model_id": raw})
            return path, raw, report
        if path.suffix.lower() not in MODEL_EXTENSIONS or not path.exists() or not path.is_file():
            report = self._record_error(PiSDErrorCodes.AI_MODEL_NOT_FOUND, "AI model file was not found in the models folder.", severity="warning", context={"model_id": raw, "path": str(path)})
            return path, safe_id, report
        return path, safe_id, None

    @staticmethod
    def _detail_shape_list(detail: dict[str, Any]) -> list[int]:
        """Return a plain Python shape list from a TensorFlow Lite tensor detail.

        TFLite runtimes commonly expose ``detail["shape"]`` as a NumPy array.
        NumPy arrays cannot be used with boolean fallback expressions such as
        ``detail.get("shape") or []`` because multi-value arrays have no single
        truth value.  Keep this conversion explicit so loading piTrainer-exported
        .tflite models does not fail before inference starts.
        """
        raw_shape = detail.get("shape")
        if raw_shape is None:
            return []
        try:
            return [int(value) for value in list(raw_shape)]
        except Exception:
            try:
                return [int(raw_shape)]
            except Exception:
                return []

    @staticmethod
    def _dtype_name(value: Any, fallback: str = "float32") -> str:
        try:
            import numpy as np

            return str(np.dtype(value).name)
        except Exception:
            return str(value or fallback)

    def _load_tflite(self, model_path: Path) -> dict[str, Any]:
        interpreter_cls = None
        backend_detail = ""
        import_errors: list[str] = []
        try:
            from tflite_runtime.interpreter import Interpreter  # type: ignore

            interpreter_cls = Interpreter
            backend_detail = "tflite_runtime"
        except Exception as exc:
            import_errors.append(f"tflite_runtime: {type(exc).__name__}: {exc}")
        if interpreter_cls is None:
            try:
                from ai_edge_litert.interpreter import Interpreter  # type: ignore

                interpreter_cls = Interpreter
                backend_detail = "ai_edge_litert"
            except Exception as exc:
                import_errors.append(f"ai_edge_litert: {type(exc).__name__}: {exc}")
        if interpreter_cls is None:
            try:
                import tensorflow as tf  # type: ignore

                interpreter_cls = tf.lite.Interpreter
                backend_detail = "tensorflow.lite"
            except Exception as exc:
                import_errors.append(f"tensorflow: {type(exc).__name__}: {exc}")
        if interpreter_cls is None:
            raise RuntimeError(
                "TFLite runtime is not installed in the Python environment running PiSD. "
                "Run: cd ~/PiDrive/PiSD && python3 scripts/install_ai_runtime.py --runtime tflite-runtime; "
                "then restart PiSD and click Load model again. "
                "If that package is unavailable on this Pi, run: python3 scripts/install_ai_runtime.py --runtime ai-edge-litert. "
                "Import attempts: " + "; ".join(import_errors)
            )
        import numpy as np

        interpreter = interpreter_cls(model_path=str(model_path))
        interpreter.allocate_tensors()
        inputs, outputs = interpreter.get_input_details(), interpreter.get_output_details()
        if len(inputs) != 1 or not 1 <= len(outputs) <= 2:
            raise ValueError("Steering TFLite requires one RGB input and one ordered pair or two scalar outputs.")
        input_info = inputs[0]
        shape = self._detail_shape_list(input_info)
        if len(shape) != 4 or shape[0] != 1 or shape[3] != 3 or shape[1] <= 0 or shape[2] <= 0 or shape[1] * shape[2] > 4096 * 4096:
            raise ValueError(f"Invalid steering TFLite NHWC RGB input shape: {shape}.")
        dtype = np.dtype(input_info.get("dtype", "float32"))
        if dtype not in (np.dtype("float32"), np.dtype("int8"), np.dtype("uint8")):
            raise ValueError(f"Unsupported steering input dtype: {dtype}.")
        for detail in [input_info, *outputs]:
            item_dtype = np.dtype(detail.get("dtype", "float32"))
            if item_dtype not in (np.dtype("float32"), np.dtype("int8"), np.dtype("uint8")):
                raise ValueError(f"Unsupported tensor dtype: {item_dtype}.")
            if item_dtype != np.dtype("float32"):
                scale, zero = detail.get("quantization", (0.0, 0))
                if not math.isfinite(float(scale)) or float(scale) <= 0:
                    raise ValueError("Invalid TFLite tensor quantization scale.")
        count_values = [math.prod(self._detail_shape_list(output)) for output in outputs]
        if (len(outputs) == 1 and count_values != [2]) or (len(outputs) == 2 and count_values != [1, 1]):
            raise ValueError("Wrong model family: expected two steering/throttle output values.")
        preflight = np.zeros(shape, dtype=np.float32)
        interpreter.set_tensor(int(input_info["index"]), self._coerce_tflite_input(preflight, input_info))
        interpreter.invoke()
        result = [self._dequantize_tflite_output(interpreter.get_tensor(int(o["index"])), o) for o in outputs]
        if any(np.asarray(out).size == 0 or not np.all(np.isfinite(out)) for out in result):
            raise ValueError("Synthetic steering inference returned empty/nonfinite values.")
        names = [str(o.get("name") if o.get("name") is not None else o.get("index", "")) for o in outputs]
        return {
            "model": interpreter, "input_details": inputs, "output_details": outputs,
            "output_names": names, "input_size": (shape[2], shape[1]),
            "input_dtype_name": self._dtype_name(input_info.get("dtype", "float32")),
            "backend": "tflite", "backend_detail": backend_detail,
        }

    def _load_keras(self, model_path: Path) -> dict[str, Any]:
        try:
            import tensorflow as tf  # type: ignore
            import numpy as np
        except Exception as exc:
            raise RuntimeError("TensorFlow/NumPy required for .keras/.h5 models.") from exc
        model = tf.keras.models.load_model(str(model_path), compile=False)
        shape = getattr(model, "input_shape", None)
        if isinstance(shape, list):
            shape = shape[0]
        if not shape or len(shape) != 4 or shape[0] not in (None, 1) or int(shape[3]) != 3:
            raise ValueError("Steering Keras model must accept one NHWC RGB image.")
        height, width = int(shape[1]), int(shape[2])
        if height <= 0 or width <= 0 or height * width > 4096 * 4096:
            raise ValueError("Invalid Keras image geometry.")
        output = model.predict(np.zeros((1, height, width, 3), dtype=np.float32), verbose=0)
        arrays = list(output.values()) if isinstance(output, dict) else (list(output) if isinstance(output, (tuple, list)) else [output])
        if sum(np.asarray(value).size for value in arrays) != 2 or not all(np.all(np.isfinite(value)) for value in arrays):
            raise ValueError("Wrong model family or invalid Keras synthetic steering output.")
        return {
            "model": model, "input_details": None, "output_details": None,
            "output_names": [str(name) for name in (getattr(model, "output_names", None) or [])],
            "input_size": (width, height), "input_dtype_name": "float32",
            "backend": "tensorflow.keras", "backend_detail": "tensorflow.keras",
        }

    def _get_frame_info(self, camera_service: Any) -> tuple[bytes, int, str, int]:
        """Return the latest shared camera frame and its frame id for AI inference.

        PiSD_0_11_6 splits camera capture, browser preview upload, and AI
        prediction into separate rates.  The AI loop reads from the shared latest
        camera frame buffer and uses the frame sequence number to avoid running
        expensive inference repeatedly on the same image.
        """
        try:
            camera_service.start()
        except Exception:
            pass

        frame = None
        seq = 0
        source_frame_at = ""
        byte_count = 0

        try:
            frame, seq, source_frame_at, byte_count = camera_service.get_jpeg_frame_info()
        except Exception:
            frame = None

        if frame is not None:
            with self._lock:
                self._last_frame_seq = int(seq or 0)
                self._last_frame_at = str(source_frame_at or "")
                self._last_frame_bytes = int(byte_count or len(frame) or 0)
            return frame, int(seq or 0), str(source_frame_at or ""), int(byte_count or len(frame) or 0)

        deadline = time.monotonic() + 1.2
        while time.monotonic() < deadline:
            try:
                frame, seq, source_frame_at, byte_count = camera_service.wait_for_jpeg_frame(timeout=0.25)
            except TypeError:
                frame, seq, source_frame_at, byte_count = camera_service.wait_for_jpeg_frame(timeout=0.25)
            if frame is not None:
                with self._lock:
                    self._last_frame_seq = int(seq or 0)
                    self._last_frame_at = str(source_frame_at or "")
                    self._last_frame_bytes = int(byte_count or len(frame) or 0)
                return frame, int(seq or 0), str(source_frame_at or ""), int(byte_count or len(frame) or 0)
            time.sleep(0.01)
        raise RuntimeError(f"No camera frame available for AI inference after camera warm-up. last_seq={seq}, bytes={byte_count}, at={source_frame_at}")

    def _get_frame(self, camera_service: Any) -> bytes:
        frame, _seq, _frame_at, _byte_count = self._get_frame_info(camera_service)
        return frame

    def _prepare_input(self, frame: bytes, *, input_size=None, backend_name=None) -> Any:
        from io import BytesIO

        import numpy as np
        from PIL import Image

        decode_start = self.performance.start()
        image = Image.open(BytesIO(frame)).convert("RGB")
        self.performance.observe_elapsed("decode", decode_start)
        resize_start = self.performance.start()
        image = image.resize(input_size if input_size is not None else self._input_size)
        # astype owns the float buffer; divide in place with identical arithmetic.
        array = np.asarray(image).astype("float32")
        array /= 255.0
        self.performance.observe_elapsed("resize", resize_start)
        with self._lock:
            backend = self._backend
        return np.expand_dims(array, axis=0), backend if backend_name is None else backend_name

    @staticmethod
    def _coerce_tflite_input(tensor: Any, input_detail: dict[str, Any]) -> Any:
        import numpy as np

        dtype = input_detail.get("dtype", tensor.dtype)
        if np.issubdtype(dtype, np.floating):
            # set_tensor copies into interpreter-owned storage. The input is
            # already owned by this inference call; avoid a same-dtype copy.
            return tensor.astype(dtype, copy=False)
        q_scale, q_zero = input_detail.get("quantization", (0.0, 0)) or (0.0, 0)
        if q_scale and float(q_scale) > 0.0:
            quantized = np.round((tensor / float(q_scale)) + float(q_zero))
        elif np.dtype(dtype) == np.dtype("uint8"):
            quantized = np.round(tensor * 255.0)
        else:
            quantized = np.round(tensor)
        info = np.iinfo(dtype)
        return np.clip(quantized, info.min, info.max).astype(dtype)

    @staticmethod
    def _dequantize_tflite_output(tensor: Any, output_detail: dict[str, Any]) -> Any:
        """Convert quantized TFLite output tensors back to float model values.

        piTrainer can export int8 TFLite models.  In that case the interpreter
        returns integer tensors and the real steering/throttle values are stored
        through the tensor quantization scale/zero-point.  Without this step the
        AI safety layer sees raw integer codes rather than the trained [-1, 1]
        command values, making the live AI output appear wrong or unresponsive.
        """
        import numpy as np

        array = np.asarray(tensor)
        dtype = output_detail.get("dtype", array.dtype)
        if np.issubdtype(dtype, np.floating):
            return array.astype("float32")
        q_scale, q_zero = output_detail.get("quantization", (0.0, 0)) or (0.0, 0)
        try:
            scale = float(q_scale or 0.0)
            zero = float(q_zero or 0.0)
        except Exception:
            scale = 0.0
            zero = 0.0
        if scale > 0.0:
            return (array.astype("float32") - zero) * scale
        return array.astype("float32")

    @staticmethod
    def _first_scalar(value: Any) -> float | None:
        import numpy as np

        try:
            values = np.asarray(value).reshape(-1).astype("float32")
        except Exception:
            return None
        if values.size <= 0:
            return None
        scalar = float(values[0])
        return scalar if math.isfinite(scalar) else None

    def _commands_from_prediction_output(self, output: Any, output_names: list[str] | None = None) -> tuple[float, float]:
        """Return steering/throttle from piTrainer Keras/TFLite output shapes.

        piTrainer's current CNN exports two named outputs: ``steering`` and
        ``throttle``. Keras may return those as a dict, a list/tuple, or a
        two-column array depending on backend and model format. TFLite may expose
        either one two-value tensor or two separate output tensors. This parser
        accepts all of those forms so PiSD can run models exported by piTrainer.
        """
        import numpy as np

        steering: float | None = None
        throttle: float | None = None

        if isinstance(output, dict):
            lowered = {str(key).lower(): value for key, value in output.items()}
            for key, value in lowered.items():
                if steering is None and "steer" in key:
                    steering = self._first_scalar(value)
                if throttle is None and ("throttle" in key or "throt" in key):
                    throttle = self._first_scalar(value)
            if steering is None and "0" in lowered:
                steering = self._first_scalar(lowered["0"])
            if throttle is None and "1" in lowered:
                throttle = self._first_scalar(lowered["1"])
        elif isinstance(output, (list, tuple)):
            names = [str(name).lower() for name in (output_names or [])]
            for index, value in enumerate(output):
                name = names[index] if index < len(names) else ""
                if steering is None and "steer" in name:
                    steering = self._first_scalar(value)
                if throttle is None and ("throttle" in name or "throt" in name):
                    throttle = self._first_scalar(value)
            if steering is None or throttle is None:
                if len(output) == 1:
                    values = np.asarray(output[0]).reshape(-1).astype("float32")
                    if steering is None and values.size >= 1:
                        steering = float(values[0])
                    if throttle is None and values.size >= 2:
                        throttle = float(values[1])
                else:
                    if steering is None and len(output) >= 1:
                        steering = self._first_scalar(output[0])
                    if throttle is None and len(output) >= 2:
                        throttle = self._first_scalar(output[1])
        else:
            values = np.asarray(output).reshape(-1).astype("float32")
            if values.size >= 1:
                steering = float(values[0])
            if values.size >= 2:
                throttle = float(values[1])

        if steering is None or not math.isfinite(float(steering)):
            steering = 0.0
        if throttle is None or not math.isfinite(float(throttle)):
            throttle = 0.0
        return clamp_float(steering, -1.0, 1.0, 0.0), clamp_float(throttle, -1.0, 1.0, 0.0)

    def _inference_snapshot(self):
        with self._lock:
            return (self._model, self._input_details, self._output_details,
                    list(self._output_names), self._input_size, self._backend)

    def _predict_from_jpeg(self, frame: bytes) -> tuple[float, float]:
        with self._inference_lock:
            return self._predict_snapshot(frame, self._inference_snapshot())

    def _predict_snapshot(self, frame, snapshot):
        model, input_details, output_details, output_names, input_size, backend = snapshot
        tensor, backend = self._prepare_input(frame, input_size=input_size, backend_name=backend)
        if backend == "tflite":
            input_detail = input_details[0]
            input_index = input_detail["index"]
            model.set_tensor(input_index, self._coerce_tflite_input(tensor, input_detail))
            model.invoke()
            outputs = [self._dequantize_tflite_output(model.get_tensor(detail["index"]), detail) for detail in output_details]
            return self._commands_from_prediction_output(outputs, output_names)
        if backend == "tensorflow.keras":
            output = model.predict(tensor, verbose=0)
            return self._commands_from_prediction_output(output, output_names)
        raise RuntimeError(f"Unsupported AI inference backend: {backend}")

    def _run_loop(self, camera_service: Any, motor_service: Any, *, unified_drive=False) -> None:
        last_tick = time.perf_counter()
        max_failures = 5
        drove_motors = False
        owned_generation = None
        with self._lock:
            watchdog = self._qualification_watchdog if self._drive_output_enabled else None
        try:
            while not self._stop_event.is_set():
                started = time.perf_counter()
                with self._lock:
                    drive_now = bool(self._running and self._mode == "drive" and self._drive_output_enabled)
                if drive_now:
                    drove_motors = True
                    with self._lock:
                        if owned_generation is None:
                            owned_generation = self._drive_motor_generation
                result = self.predict_once(camera_service, motor_service, drive=drive_now)
                if type(result.get("motor_generation")) is int:
                    owned_generation = result["motor_generation"]
                elapsed = time.perf_counter() - started
                self.performance.observe_ms("controller_loop", elapsed * 1000.0)
                interval = 1.0 / max(1.0, float(self._settings.get("update_hz", 20.0)))
                if not result.get("ok"):
                    with self._lock:
                        self._loop_consecutive_failures += 1
                        failures = int(self._loop_consecutive_failures)
                    if (unified_drive and drive_now) or failures >= max_failures:
                        break
                    time.sleep(max(0.08, interval - elapsed))
                    continue
                with self._lock:
                    self._loop_consecutive_failures = 0
                    self._last_loop_hz = 1.0 / max(0.001, time.perf_counter() - last_tick)
                last_tick = time.perf_counter()
                time.sleep(max(0.0, interval - elapsed))
        except Exception as exc:
            self._record_error(PiSDErrorCodes.AI_RUNTIME_FAILED, f"AI runtime loop failed: {exc}", exc=exc)
        finally:
            if watchdog is not None:
                watchdog.close()
            actuator_status = None
            if drove_motors:
                try:
                    self._stop_owned_output(motor_service, owned_generation)
                    actuator_status = self._remember_actuator_fault(motor_service)
                except Exception:
                    pass
            with self._lock:
                self._running = False
                self._mode = "idle"
                self._drive_output_enabled = False
                self._manual_throttle = self._manual_throttle_deadline = 0.0
                self._thread = None
                if drove_motors:
                    self._last_motor = {"left": 0.0, "right": 0.0}
                    if actuator_status and actuator_status.get("adapter_output_confirmed") is False:
                        self._last_motor.update(adapter_output_confirmed=False, adapter_accepted_output=None)
