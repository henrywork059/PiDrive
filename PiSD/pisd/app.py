from __future__ import annotations

import json
import os
import shutil
import time
from io import BytesIO
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from pisd import __version__
from pisd.core.errors import ErrorReporter, PiSDErrorCodes, ok_payload, report_payload
from pisd.core.request_trace import install_mutation_trace
from pisd.core.access_control import configured_access_token, configured_operator_pin, install_access_control
from pisd.core.v17_authority import install_authority_fence
from pisd.core.ai_recording_transition import AIRecordingTransition
from pisd.core.recovery_journal import RecoveryJournal
from pisd.core.preflight import build_preflight
from pisd.core.recent_events import RecentEvents, ROUTES
from pisd.core.panel_contracts import build_panel_testing_manifest, get_panel_contracts
from pisd.core.presentation_registry import build_presentation_manifest
from pisd.core.settings_manager import SettingsManager
from pisd.core.value_utils import clamp_float
from pisd.services.camera_service import CameraService
from pisd.services.motor_service import MotorService
from pisd.services.recording_service import RecordingService
from pisd.services.ai_drive_service import AIDriveService

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULTS_PATH = PROJECT_ROOT / "config" / "defaults.json"
RUNTIME_SETTINGS_PATH = PROJECT_ROOT / "config" / "runtime_settings.json"
APP_ERRORS = ErrorReporter("app")
WEB_ROOT = Path(__file__).resolve().parent / "web"
WEB_TEMPLATE_DIR = WEB_ROOT / "templates"
WEB_STATIC_DIR = WEB_ROOT / "static"


def load_defaults(path: Path | str | None = None) -> dict[str, Any]:
    defaults_path = Path(path) if path is not None else DEFAULTS_PATH
    try:
        with defaults_path.open("r", encoding="utf-8") as handle:
            data = json.load(handle)
        if not isinstance(data, dict):
            APP_ERRORS.report(
                PiSDErrorCodes.APP_CONFIG_LOAD_FAILED,
                "config/defaults.json did not contain a JSON object; using empty defaults.",
                severity="warning",
                context={"path": str(defaults_path)},
            )
            return {}
        return data
    except Exception as exc:
        APP_ERRORS.report(
            PiSDErrorCodes.APP_CONFIG_LOAD_FAILED,
            f"Failed to load config/defaults.json; using empty defaults: {exc}",
            severity="warning",
            context={"path": str(defaults_path)},
            exc=exc,
        )
        return {}


def create_app(
    hardware_enabled: bool = False,
    *,
    emulator: Any | None = None,
    runtime_root: Path | str | None = None,
    defaults_path: Path | str | None = None,
    emulator_frame_port: int | None = None,
    qualify_actuator_recovery: bool = False,
    qualify_ai_watchdog: bool = False,
    qualify_unified_ai_watchdog: bool = False,
    experimental_physical_overlay: bool = False,
    diagnostics_only: bool = False,
    diagnostics_physical_camera: bool = False,
):
    if type(diagnostics_only) is not bool or type(diagnostics_physical_camera) is not bool:
        raise ValueError("Diagnostic mode flags must be explicit booleans.")
    if diagnostics_physical_camera and not diagnostics_only:
        raise ValueError("Physical diagnostic camera requires diagnostics-only mode.")
    if diagnostics_only:
        if (hardware_enabled is not False or experimental_physical_overlay or qualify_actuator_recovery
                or qualify_ai_watchdog or qualify_unified_ai_watchdog
                or (diagnostics_physical_camera and emulator is not None)
                or (emulator is not None and runtime_root is None)
                or (emulator_frame_port is not None and (emulator is None
                    or type(emulator_frame_port) is not int or not 1024 <= emulator_frame_port <= 65535))):
            raise ValueError("Diagnostics-only cannot coexist with driving or actuator qualification.")
        from pisd.core.ai06_diagnostics import create_diagnostics_app
        diagnostic_root = Path(runtime_root).resolve() if runtime_root is not None else PROJECT_ROOT
        return create_diagnostics_app(diagnostic_root, defaults_path or DEFAULTS_PATH,
                                      physical_camera=diagnostics_physical_camera, emulator=emulator,
                                      emulator_frame_port=emulator_frame_port)

    if type(experimental_physical_overlay) is not bool or (experimental_physical_overlay and (hardware_enabled is not True or emulator is not None)):
        raise ValueError("Experimental physical overlay preview requires explicit hardware mode and no emulator.")
    if type(qualify_actuator_recovery) is not bool or (qualify_actuator_recovery and (hardware_enabled or runtime_root is None)):
        raise ValueError("Actuator recovery qualification requires an explicit isolated hardware-disabled workspace.")
    if type(qualify_ai_watchdog) is not bool or (qualify_ai_watchdog and not qualify_actuator_recovery):
        raise ValueError("D02 qualification requires explicit isolated D01 simulation mode.")
    if type(qualify_unified_ai_watchdog) is not bool or (qualify_unified_ai_watchdog and (
            not qualify_ai_watchdog or not qualify_actuator_recovery or hardware_enabled is not False
            or emulator is None or runtime_root is None)):
        raise ValueError("Unified AI watchdog candidate requires explicit isolated virtual D01/D02 mode.")
    if emulator is not None and hardware_enabled:
        raise ValueError("PiSD Emulator cannot be started with hardware enabled.")
    if emulator_frame_port is not None and (emulator is None or type(emulator_frame_port) is not int or not 1024 <= emulator_frame_port <= 65535):
        raise ValueError("Frame permission requires an emulator and a valid local control port.")
    try:
        from flask import Flask, Response, g, jsonify, render_template, request, send_file, url_for
    except ImportError as exc:  # pragma: no cover
        APP_ERRORS.report(
            PiSDErrorCodes.APP_DEPENDENCY_MISSING,
            "Flask is not installed. Run: python -m pip install -r requirements.txt",
            exc=exc,
        )
        raise RuntimeError(
            f"{PiSDErrorCodes.APP_DEPENDENCY_MISSING}: Flask is not installed. "
            "Run: python -m pip install -r requirements.txt"
        ) from exc

    # Reject invalid access configuration before constructing hardware services.
    access_token = configured_access_token()
    operator_pin = configured_operator_pin()
    data_root = Path(runtime_root).resolve() if runtime_root is not None else PROJECT_ROOT
    # Qualification roots are deliberately single-use. A restarted process
    # cannot silently forget an unresolved fault, even with opt-in disabled.
    # This is a conservative development guard, not a production crash journal.
    recovery_marker = data_root / ".ci1b-recovery-session"
    if os.path.lexists(recovery_marker):
        raise RuntimeError("Qualification workspace already used; restart recovery is not qualified.")
    journal_path = data_root / RecoveryJournal.DIRECTORY
    if os.path.lexists(journal_path) and not qualify_unified_ai_watchdog:
        raise RuntimeError("Persistent qualification workspace requires its isolated unified opt-in.")
    if qualify_unified_ai_watchdog and data_root == PROJECT_ROOT.resolve():
        raise ValueError("Qualification cannot use the normal PiSD workspace.")
    if qualify_actuator_recovery and not qualify_unified_ai_watchdog:
        if data_root == PROJECT_ROOT.resolve():
            raise ValueError("Qualification cannot use the normal PiSD workspace.")
        data_root.mkdir(parents=True, exist_ok=True)
        with recovery_marker.open("x", encoding="utf-8") as marker:
            marker.write("CI1-B isolated single-use qualification workspace\n")
            marker.flush()
            os.fsync(marker.fileno())
    journal = RecoveryJournal(data_root) if qualify_unified_ai_watchdog else None
    isolated_defaults = Path(defaults_path) if defaults_path is not None else data_root / "config" / "defaults.json"
    if runtime_root is not None and not isolated_defaults.exists():
        isolated_defaults.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(DEFAULTS_PATH, isolated_defaults)
    defaults = load_defaults(isolated_defaults if runtime_root is not None or defaults_path is not None else None)
    # Keep the ordinary runtime path contract (including isolated fixture overrides).
    # Only an explicitly supplied workspace redirects persistent settings.
    settings_path = data_root / "config" / "runtime_settings.json" if runtime_root is not None else RUNTIME_SETTINGS_PATH
    settings_manager = SettingsManager(settings_path, defaults)
    runtime_settings = settings_manager.get()
    camera_provider = emulator.render_frame if emulator is not None else None
    motor_output_sink = emulator.set_motor_outputs if emulator is not None else None
    camera_service = CameraService(runtime_settings.get("camera") or defaults.get("camera"), hardware_enabled=hardware_enabled, frame_provider=camera_provider)
    motor_service = MotorService(runtime_settings.get("motor") or defaults.get("motor"), hardware_enabled=hardware_enabled, output_sink=motor_output_sink,
                                 **({"qualify_actuator_recovery":True} if qualify_actuator_recovery else {}),
                                 **({"qualify_ai_watchdog":True} if qualify_ai_watchdog else {}))
    source_metadata = {"kind": "synthetic_simulation", "generated_by": "PiSD_Emulator", "physical_camera": False} if emulator is not None else None
    recording_service = RecordingService(data_root, settings_provider=settings_manager.get, source_metadata=source_metadata)
    recording_transition = AIRecordingTransition(recording_service)
    ai_drive_service = AIDriveService(data_root, runtime_settings.get("ai_mode") or {},
                                      **({"qualify_ai_watchdog":True} if qualify_ai_watchdog else {}),
                                      **({"qualify_unified_ai_watchdog":True} if qualify_unified_ai_watchdog else {}))

    app = Flask(
        __name__,
        template_folder=str(WEB_TEMPLATE_DIR),
        static_folder=str(WEB_STATIC_DIR),
        static_url_path="/testing/static",
    )
    app.config["pisd_services"] = {"camera": camera_service, "motor": motor_service, "settings": settings_manager, "recording": recording_service, "ai_drive": ai_drive_service}
    app.config["pisd_runtime_mode"] = "emulator" if emulator is not None else ("hardware" if hardware_enabled else "basic_simulation")
    app.config["pisd_emulator"] = emulator
    app.config["pisd_version"] = __version__
    app.config["pisd_errors"] = APP_ERRORS
    install_mutation_trace(app)
    install_access_control(app, access_token, operator_pin=operator_pin, emulator_frame_port=emulator_frame_port)
    # Exclusive journal ownership was acquired before settings/services.
    authority_fence = install_authority_fence(app, motor_service, ai_drive_service,
                                              qualify_actuator_recovery=qualify_actuator_recovery,
                                              recording_transition=recording_transition,
                                              recovery_journal=journal)
    recent_events = RecentEvents()

    @app.after_request
    def observe_operator_event(response):
        if request.method == 'POST' and request.endpoint in ROUTES:
            recent_events.observe(request.endpoint, response.status_code,
                                  response.get_json(silent=True) if response.is_json else None)
        return response

    @app.get('/api/recent-events')
    def api_recent_events():
        return jsonify(ok=True, capacity=recent_events.capacity, events=recent_events.snapshot())

    @app.context_processor
    def inject_pisd_asset_helpers():
        def static_asset(filename: str) -> str:
            # V17 candidates can change without a component version bump.
            # Bind asset URLs to local file revision on these pages only.
            if request.endpoint == "v17_drive" or (request.endpoint == "settings_tab" and request.args.get("layout") == "v17"):
                try:
                    revision = (WEB_STATIC_DIR / filename).stat()
                    return url_for("static", filename=filename, v=__version__,
                                   rev=f"{revision.st_mtime_ns:x}-{revision.st_size:x}")
                except OSError:
                    pass
            return url_for("static", filename=filename, v=__version__)

        return {"static_asset": static_asset, "pisd_version": __version__}

    @app.after_request
    def add_static_cache_headers(response):
        if (request.path.startswith("/testing/static/") or request.endpoint == "v17_drive"
                or (request.endpoint == "settings_tab" and request.args.get("layout") == "v17")):
            response.headers["Cache-Control"] = "no-store, max-age=0"
        return response

    def all_errors(limit: int = 10) -> dict[str, Any]:
        return {
            "app": APP_ERRORS.history(limit=limit),
            "camera": camera_service.errors.history(limit=limit),
            "motor": motor_service.errors.history(limit=limit),
            "settings": settings_manager.errors.history(limit=limit),
            "recording": recording_service.errors.history(limit=limit),
            "ai_mode": ai_drive_service.errors.history(limit=limit),
        }

    def manual_throttle_admission(state: dict[str, Any]) -> dict[str, Any]:
        """Runtime capability only; never a driving claim or physical permission.

        AI06 integration boundary: until the physical profile is independently
        qualified and explicitly authorized, there is no physical admission.
        Neither request data, persisted preferences nor an opt-in overlay can
        change this decision.
        """
        virtual = (hardware_enabled is False
                   and app.config.get("pisd_runtime_mode") == "emulator"
                   and app.config.get("pisd_emulator") is not None
                   and state.get("adapter") == "emulator"
                   and state.get("hardware_enabled") is False
                   and state.get("hardware_requested") is False)
        return {
            "allowed": virtual,
            "physical_authorized": False,
            "profile": ("isolated_unified_20hz" if qualify_unified_ai_watchdog else "ordinary_emulator") if virtual else "blocked",
            "reason": "" if virtual else "Manual throttle driving is emulator-only until qualified.",
        }

    def ai_admission_readback() -> dict[str, Any]:
        result = {"manual_throttle_admission": manual_throttle_admission(motor_service.status())}
        if qualify_unified_ai_watchdog:
            result["isolated_actuator_recovery"] = authority_fence.recovery_status()
        return result

    def build_status() -> dict[str, Any]:
        return {
            **ai_admission_readback(),
            "app": "PiSD",
            "version": __version__,
            "hardware_requested": bool(hardware_enabled),
            "runtime_mode": app.config["pisd_runtime_mode"],
            "emulator": emulator.status() if emulator is not None else None,
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "code": PiSDErrorCodes.OK,
            "camera": camera_service.status(),
            "motor": motor_service.status(),
            "errors": all_errors(limit=5),
            "settings": settings_manager.get(),
            "config_recovery": settings_manager.recovery_status(),
            "recording": recording_service.status(),
            "ai_mode": ai_drive_service.status(),
            "safety": ai_drive_service.safety_status(),
        }

    def get_json_payload() -> tuple[dict[str, Any], Any | None]:
        if not request.data:
            return {}, None
        data = request.get_json(silent=True)
        if data is None:
            report = APP_ERRORS.report(
                PiSDErrorCodes.API_INVALID_JSON,
                "Request body was not valid JSON.",
                context={"path": request.path},
            )
            return {}, report
        if not isinstance(data, dict):
            report = APP_ERRORS.report(
                PiSDErrorCodes.API_INVALID_JSON,
                "JSON payload must be an object.",
                context={"path": request.path, "payload_type": type(data).__name__},
            )
            return {}, report
        return data, None

    def test_gui_manifest() -> dict[str, Any]:
        return {
            "app": "PiSD",
            "version": __version__,
            "code": PiSDErrorCodes.OK,
            "message": "Testing server GUI endpoint manifest loaded.",
            "pages": ["/", "/manual-drive", "/ai-mode", "/motor-tuning", "/settings", "/dashboard", "/testing", "/panel-presentation", "/panel-testing"],
            "front_page": {"path": "/", "purpose": "Mode selection landing page."},
            "manual_drive": {"path": "/manual-drive", "purpose": "Simple user driving page with camera preview, status, STOP, manual pad, and training-data recording."},
            "ai_mode": {"path": "/ai-mode", "purpose": "AI model loading, preview prediction, and guarded AI drive mode."},
            "motor_tuning": {"path": "/motor-tuning", "purpose": "Cleared calibration workspace prepared for a rebuilt motor tuning layout."},
            "settings_tab": {"path": "/settings", "purpose": "Settings tab for camera/motor/system API checks."},
            "main_dashboard": {"path": "/dashboard", "purpose": "Legacy/development dashboard shell kept for bench comparison; Manual Drive and AI Mode are the current driving pages."},
            "panel_presentation": {"path": "/panel-presentation", "purpose": "Browser-local panel presentation settings that apply across pages."},
            "static_base": "/testing/static/",
            "endpoints": [
                {"method": "GET", "path": "/api/status", "purpose": "Read full PiSD camera/motor/error status."},
                {"method": "GET", "path": "/api/errors", "purpose": "Read recent app, camera, and motor error history."},
                {"method": "POST", "path": "/api/errors/clear", "purpose": "Clear error history."},
                {"method": "POST", "path": "/api/camera/start", "purpose": "Start camera service."},
                {"method": "POST", "path": "/api/camera/stop", "purpose": "Stop camera service."},
                {"method": "GET", "path": "/api/camera/config", "purpose": "Read current camera settings."},
                {"method": "GET", "path": "/api/camera/capabilities", "purpose": "Read Picamera2 capabilities when available."},
                {"method": "POST", "path": "/api/camera/apply", "purpose": "Apply camera settings and restart camera."},
                {"method": "GET", "path": "/api/camera/frame.jpg", "purpose": "Fetch one cached JPEG frame/snapshot."},
                {"method": "GET", "path": "/video_feed", "purpose": "Multipart MJPEG live preview feed throttled by global camera.live_preview_fps."},
                {"method": "GET", "path": "/api/camera/fps-stats", "purpose": "Read measured camera capture, encode, and frame-byte statistics."},
                {"method": "GET", "path": "/api/presentation/manifest", "purpose": "Read shared style/presentation source-of-truth and page layout contracts."},
                {"method": "GET", "path": "/api/motor/config", "purpose": "Read current motor settings."},
                {"method": "POST", "path": "/api/motor/apply", "purpose": "Apply motor settings without moving the car."},
                {"method": "POST", "path": "/api/motor/test-channel", "purpose": "Test one motor side/direction/speed/duration."},
                {"method": "POST", "path": "/api/motor/tune-run", "purpose": "Run a timed straight/turn tuning command through the normal motor steering algorithm, then stop."},
                {"method": "POST", "path": "/api/control/manual", "purpose": "Send guarded manual steering/throttle command using saved Manual Drive speed policy."},
                {"method": "POST", "path": "/api/control/heartbeat", "purpose": "Renew an existing manual command lease without replaying motor commands."},
                {"method": "POST", "path": "/api/control/stop", "purpose": "Emergency stop / set outputs to zero."},
                {"method": "GET", "path": "/api/recording/status", "purpose": "Read capture/recording state and output folders."},
                {"method": "POST", "path": "/api/recording/capture", "purpose": "Save one traceable frame and JSON record."},
                {"method": "POST", "path": "/api/recording/start", "purpose": "Start frame recording to an ordered session folder."},
                {"method": "POST", "path": "/api/recording/stop", "purpose": "Stop recording and finalise the session manifest."},
                {"method": "GET", "path": "/api/recording/items", "purpose": "List recording and snapshot folders available for download/delete."},
                {"method": "GET", "path": "/api/recording/download.zip", "purpose": "Download a selected recording or snapshot folder as a zip."},
                {"method": "POST", "path": "/api/recording/delete", "purpose": "Delete a selected recording or snapshot folder."},
                {"method": "GET", "path": "/api/ai/status", "purpose": "Read AI mode, model, prediction, and safety status."},
                {"method": "GET", "path": "/api/ai/models", "purpose": "List trained model files under PiSD/models."},
                {"method": "POST", "path": "/api/ai/upload-model", "purpose": "Upload a piTrainer-exported model file into PiSD/models."},
                {"method": "POST", "path": "/api/ai/delete-model", "purpose": "Delete a selected model file from PiSD/models."},
                {"method": "POST", "path": "/api/ai/config", "purpose": "Save AI safety/config limits."},
                {"method": "POST", "path": "/api/ai/manual-correction", "purpose": "Update the live Manual Drive-style correction vector added to AI output before the safety limiter."},
                {"method": "POST", "path": "/api/ai/load-model", "purpose": "Load a trained AI model."},
                {"method": "POST", "path": "/api/ai/start", "purpose": "Start AI preview-only or guarded AI drive loop."},
                {"method": "POST", "path": "/api/ai/stop", "purpose": "Stop AI mode and stop motors when needed."},
            ],
            "known_good_camera": {
                "visual_reference": "03_request_awb_off_lock",
                "array_reference": "91_array_rgb_confirmed_correct",
                "capture_source": "request",
                "array_color_order": "rgb",
                "default_profile": "ov5647_request_locked_awb_03",
                "auto_white_balance": False,
                "awb_settle_seconds": 1.0,
                "colour_gains_red": 0.0,
                "colour_gains_blue": 0.0,
                "live_preview_endpoint": "/video_feed",
                "fps_stats_endpoint": "/api/camera/fps-stats",
                "fast_preview_preset": {
                    "capture_source": "array",
                    "array_color_order": "rgb",
                    "width": 426,
                    "height": 240,
                    "fps": 30,
                    "live_preview_fps": 20,
                    "preview_quality": 50,
                    "buffer_count": 4,
                    "queue": True,
                },
            },
            "safety": {
                "motor_output_default": "locked",
                "real_motor_channel_tests_require_enable_motor_output": True,
                "ai_drive_requires_loaded_model": True,
                "ai_drive_requires_safety_ack": True,
                "ai_drive_requires_enable_motor_output": True,
                "keep_wheels_lifted": True,
            },
        }


    def panel_testing_manifest() -> dict[str, Any]:
        return build_panel_testing_manifest(__version__)

    def panel_contracts_payload() -> dict[str, Any]:
        return ok_payload(
            "Panel API contracts loaded.",
            panels=get_panel_contracts(),
            contract_failure_code=PiSDErrorCodes.TEST_PANEL_API_CONTRACT_FAILED,
            future_placeholder_code=PiSDErrorCodes.TEST_PANEL_CONTRACT_SKIPPED,
        )

    @app.get("/")
    def front_page():
        return render_template(
            "front_page.html",
            initial_status=build_status(),
            manifest=test_gui_manifest(),
        )

    @app.get("/drive")
    def v17_drive():
        # Opt-in presentation only. The original route/controller and all
        # existing authorization, safety and mutation contracts stay intact.
        mode = request.args.get("mode", "manual")
        if mode not in ("manual", "ai"):
            return "Unknown driving mode.", 400
        # Explicit process opt-in selects Physical V1 throughout this
        # experimental cockpit session, including login and Settings return.
        # Unflagged hardware and Classic defaults remain unchanged.
        hardware_preview = experimental_physical_overlay and hardware_enabled
        physical_candidate = request.args.get("overlay") == "physical_v1" or hardware_preview
        if physical_candidate and not hardware_preview and (hardware_enabled or emulator is None):
            return "Physical overlay candidate is available only in the isolated emulator or explicitly enabled experimental hardware preview.", 403
        return render_template(
            "v17_cockpit.html",
            v17_mode="ai",  # Unified cockpit; both historical query values remain valid.
            v17_unified=True,
            v17_physical_candidate=physical_candidate,
            v17_physical_hardware_preview=hardware_preview,
            v17_isolated_unified_watchdog=qualify_unified_ai_watchdog,
            initial_status=build_status(),
        )

    @app.get("/manual-drive")
    def manual_drive():
        return render_template(
            "manual_drive.html",
            initial_status=build_status(),
        )

    @app.get("/ai-mode")
    def ai_mode():
        return render_template(
            "ai_mode.html",
            initial_status=build_status(),
        )

    @app.get("/motor-tuning")
    def motor_tuning():
        return render_template(
            "motor_tuning.html",
            initial_status=build_status(),
        )

    @app.get("/autopilot")
    def legacy_autopilot_alias():
        # PiSD_0_5_2: the earlier scripted Autopilot route is superseded by AI Mode.
        # Keep this alias so older bookmarks open the AI page, not a scripted runner.
        return render_template(
            "ai_mode.html",
            initial_status=build_status(),
            legacy_autopilot_alias=True,
        )

    @app.get("/settings")
    def settings_tab():
        if request.args.get("layout") == "v17":
            from pisd.core.v17_settings import FIELDS
            mode = request.args.get("return", "manual")
            if mode not in ("manual", "ai"):
                return "Unknown return mode.", 400
            return render_template("v17_settings.html", initial_status=build_status(),
                                   settings_fields=FIELDS, return_mode=mode)
        return render_template(
            "settings_tab.html",
            initial_status=build_status(),
        )

    @app.get("/dashboard")
    def main_dashboard():
        return render_template(
            "main_dashboard.html",
            initial_status=build_status(),
        )

    @app.get("/testing")
    def index():
        return render_template(
            "testing_server.html",
            initial_status=build_status(),
            manifest=test_gui_manifest(),
        )

    @app.get("/api/test-gui/manifest")
    def api_test_gui_manifest():
        return jsonify(test_gui_manifest())

    @app.get("/panel-presentation")
    def panel_presentation():
        return render_template(
            "panel_presentation.html",
            initial_status=build_status(),
        )

    @app.get("/panel-testing")
    def panel_testing():
        return render_template(
            "panel_testing.html",
            initial_status=build_status(),
            panel_manifest=panel_testing_manifest(),
        )

    @app.get("/api/panel-presentation/manifest")
    def api_panel_presentation_manifest():
        presentation = build_presentation_manifest(__version__)
        return jsonify(ok_payload(
            "Panel presentation settings manifest loaded.",
            storage_key="pisd.panelPresentation.v1",
            path="/panel-presentation",
            applies_to=["/", "/manual-drive", "/ai-mode", "/motor-tuning", "/settings", "/testing", "/dashboard", "/panel-testing", "/panel-presentation"],
            controls=presentation["controls"],
            source_of_truth="pisd/core/presentation_registry.py",
            design_system_css="css/pisd_design_system.css",
            page_layout_contracts=presentation["page_layout_contracts"],
        ))


    @app.get("/api/presentation/manifest")
    def api_presentation_manifest():
        return jsonify(ok_payload("Presentation design-system manifest loaded.", presentation=build_presentation_manifest(__version__)))

    @app.get("/api/panel-testing/manifest")
    def api_panel_testing_manifest():
        return jsonify(panel_testing_manifest())

    @app.get("/api/panel-testing/contracts")
    def api_panel_testing_contracts():
        return jsonify(panel_contracts_payload())

    def apply_runtime_settings(settings: dict[str, Any]) -> tuple[bool, str]:
        try:
            if isinstance(settings.get("camera"), dict):
                camera_ok, camera_message, _ = camera_service.apply_settings(settings.get("camera"), restart=True)
                if not camera_ok:
                    raise RuntimeError(f"Camera settings could not be applied: {camera_message}")
            if isinstance(settings.get("motor"), dict):
                motor_service.apply_settings(settings.get("motor"))
            if isinstance(settings.get("ai_mode"), dict):
                ai_drive_service.apply_settings(settings.get("ai_mode"))
            return True, "Runtime settings applied to camera, motor, and AI mode services."
        except Exception as exc:
            report = settings_manager.errors.report(
                PiSDErrorCodes.SETTINGS_APPLY_FAILED,
                f"Failed to apply runtime settings: {exc}",
                exc=exc,
            )
            return False, report.message

    @app.get("/api/settings")
    def api_settings_get():
        extra = {"defaults": settings_manager.defaults} if request.args.get("layout") == "v17" else {}
        return jsonify(ok_payload("Runtime settings loaded.", settings=settings_manager.get(), schema=settings_manager.schema(), config_recovery=settings_manager.recovery_status(), **extra))

    @app.get("/api/settings/schema")
    def api_settings_schema():
        return jsonify(ok_payload("Runtime settings schema loaded.", schema=settings_manager.schema()))

    @app.post("/api/settings")
    def api_settings_save():
        data, json_error = get_json_payload()
        if json_error is not None:
            return jsonify(report_payload(False, json_error)), 400
        ok, settings, report = settings_manager.save(data)
        return jsonify(report_payload(ok, report, "Runtime settings saved." if ok else "Runtime settings were not saved.", settings=settings, config_recovery=settings_manager.recovery_status())), 200 if ok else 400

    @app.post("/api/settings/apply")
    def api_settings_apply():
        data, json_error = get_json_payload()
        if json_error is not None:
            return jsonify(report_payload(False, json_error)), 400
        if request.headers.get("X-PiSD-Settings-Transaction") == "1":
            from pisd.core.v17_settings import validated_partial
            try:
                partial = validated_partial(data.get("changes"))
            except (ValueError, TypeError) as exc:
                return jsonify(ok=False, message=str(exc), settings=settings_manager.get()), 400
            expected = data.get("expected")
            if not isinstance(expected, dict):
                return jsonify(ok=False, message="Confirmed settings readback required."), 400
            groups = set(partial) & {"camera", "motor", "ai_mode"}
            # The existing authority fence holds its lock for this route.
            # Snapshot effective state, not only persisted settings, for rollback.
            if "camera" in groups and recording_service.status().get("active_session"):
                return jsonify(ok=False, message="Finish recording before changing camera settings."), 409
            # Compare only configuration, never counters, timestamps, error
            # history or last-command diagnostics returned by get_config().
            def config_only(service):
                with service._lock:
                    return service.config.as_dict()

            before_camera = camera_service.status() if "camera" in groups else {}
            was_running = before_camera.get("running") is True
            effective = {}
            if "camera" in groups:
                effective["camera"] = config_only(camera_service)
            if "motor" in groups:
                effective["motor"] = config_only(motor_service)
            if "ai_mode" in groups:
                effective["ai_mode"] = ai_drive_service.status()["settings"]

            def apply_selected(candidate):
                # Apply only touched keys, not a potentially stale full config.
                requested = {group: {key: candidate[group][key] for key in partial[group]}
                             for group in groups}
                ok, message = apply_runtime_settings(requested)
                if not ok:
                    return False, message
                actual = {}
                if "camera" in groups:
                    actual["camera"] = config_only(camera_service)
                    state = camera_service.status()
                    if state.get("running") is not was_running or (was_running and state.get("backend") != before_camera.get("backend")):
                        return False, "Camera running state or backend changed unexpectedly."
                if "motor" in groups:
                    actual["motor"] = config_only(motor_service)
                if "ai_mode" in groups:
                    actual["ai_mode"] = ai_drive_service.status()["settings"]
                for group, values in requested.items():
                    if any(actual[group].get(key) != value for key, value in values.items()):
                        return False, "Runtime readback differs from requested settings."
                return True, message

            def restore():
                # Try every affected service even if another restore fails.
                outcomes = []
                for group in ("camera", "motor", "ai_mode"):
                    if group in effective:
                        try:
                            ok, _ = apply_runtime_settings({group: effective[group]})
                            outcomes.append(ok)
                        except Exception:
                            outcomes.append(False)
                if "camera" in groups:
                    state = camera_service.status()
                    if was_running and not state.get("running"):
                        started, _ = camera_service.start()
                        outcomes.append(started)
                    elif not was_running and state.get("running"):
                        stopped, _ = camera_service.stop()
                        outcomes.append(stopped)
                    state = camera_service.status()
                    outcomes.append(config_only(camera_service) == effective["camera"]
                                    and state.get("running") is was_running
                                    and (not was_running or state.get("backend") == before_camera.get("backend")))
                if "motor" in groups:
                    outcomes.append(config_only(motor_service) == effective["motor"])
                if "ai_mode" in groups:
                    outcomes.append(ai_drive_service.status()["settings"] == effective["ai_mode"])
                return all(outcomes)

            result, status = settings_manager.apply_transaction(expected, partial, apply_selected, restore)
            return jsonify(result), status
        ok, settings, report = settings_manager.save(data) if data else (True, settings_manager.get(), None)
        if not ok:
            return jsonify(report_payload(False, report, "Runtime settings were not saved.", settings=settings)), 400
        applied, message = apply_runtime_settings(settings)
        if not applied:
            latest = settings_manager.errors.latest()
            return jsonify(report_payload(False, latest, message, settings=settings)), 500
        return jsonify(ok_payload(message, settings=settings, camera=camera_service.get_config(), motor=motor_service.get_config(), ai=ai_drive_service.status()))

    @app.post("/api/settings/reset")
    def api_settings_reset():
        data, json_error = get_json_payload()
        if json_error is not None:
            return jsonify(report_payload(False, json_error)), 400
        if data.get('confirm') is not True:
            return jsonify(ok=False, code=PiSDErrorCodes.SETTINGS_INVALID_PAYLOAD, message='Explicit reset confirmation required; no settings were changed.'), 400
        ok, settings, report = settings_manager.reset()
        if not ok:
            return jsonify(report_payload(False, report, "Runtime settings reset failed.", settings=settings)), 500
        applied, message = apply_runtime_settings(settings)
        if not applied:
            latest = settings_manager.errors.latest()
            return jsonify(report_payload(False, latest, message, settings=settings)), 500
        return jsonify(ok_payload("Runtime settings reset to defaults.", settings=settings, camera=camera_service.get_config(), motor=motor_service.get_config(), ai=ai_drive_service.status()))

    @app.get("/api/status")
    def api_status():
        return jsonify(build_status())

    @app.get("/api/preflight")
    def api_preflight():
        # No camera.start(), motor.update(), AI model load or settings writes.
        return jsonify(build_preflight(
            hardware_requested=bool(hardware_enabled),
            camera=camera_service.status(),
            motor=motor_service.status(),
            ai=ai_drive_service.status(),
            safety=ai_drive_service.safety_status(),
            project_root=PROJECT_ROOT,
        ))

    @app.get("/api/safety/status")
    def api_safety_status():
        return jsonify({"ok": True, "safety": ai_drive_service.safety_status()})

    @app.post("/api/safety/rearm")
    def api_safety_rearm():
        data, json_error = get_json_payload()
        if json_error is not None:
            return jsonify(report_payload(False, json_error)), 400
        result = ai_drive_service.rearm_camera_fault(
            camera_service, motor_service, confirm=data.get("confirm")
        )
        return jsonify(result), 200 if result.get("ok") else 409

    @app.get("/api/errors")
    def api_errors():
        return jsonify(ok_payload("Recent PiSD error reports.", errors=all_errors(limit=25)))

    @app.post("/api/errors/clear")
    def api_errors_clear():
        APP_ERRORS.clear()
        camera_service.errors.clear()
        motor_service.errors.clear()
        settings_manager.errors.clear()
        recording_service.errors.clear()
        ai_drive_service.errors.clear()
        return jsonify(ok_payload("Error history cleared."))

    @app.post("/api/camera/start")
    def api_camera_start():
        try:
            ok, message = camera_service.start()
            report = camera_service.errors.latest() if camera_service.last_error else None
            return jsonify(report_payload(ok, report, message, camera=camera_service.status()))
        except Exception as exc:
            report = APP_ERRORS.report(PiSDErrorCodes.API_SERVICE_EXCEPTION, f"Camera start API failed: {exc}", exc=exc)
            return jsonify(report_payload(False, report)), 500

    @app.post("/api/camera/stop")
    def api_camera_stop():
        try:
            ok, message = camera_service.stop()
            report = camera_service.errors.latest() if camera_service.last_error else None
            return jsonify(report_payload(ok, report, message, camera=camera_service.status()))
        except Exception as exc:
            report = APP_ERRORS.report(PiSDErrorCodes.API_SERVICE_EXCEPTION, f"Camera stop API failed: {exc}", exc=exc)
            return jsonify(report_payload(False, report)), 500

    @app.get("/api/camera/config")
    def api_camera_config():
        return jsonify(ok_payload(
            "Camera config loaded from global runtime settings.",
            config=camera_service.get_config(),
            settings=settings_manager.get(),
            source_of_truth="config/runtime_settings.json:camera",
        ))

    @app.get("/api/camera/capabilities")
    def api_camera_capabilities():
        try:
            return jsonify(ok_payload("Camera capabilities loaded.", capabilities=camera_service.get_capabilities()))
        except Exception as exc:
            report = APP_ERRORS.report(PiSDErrorCodes.API_SERVICE_EXCEPTION, f"Camera capabilities API failed: {exc}", exc=exc)
            return jsonify(report_payload(False, report)), 500

    @app.post("/api/camera/apply")
    def api_camera_apply():
        data, json_error = get_json_payload()
        if json_error is not None:
            return jsonify(report_payload(False, json_error)), 400
        try:
            ok, message, config = camera_service.apply_settings(data, restart=True)
            settings_saved, settings, settings_report = settings_manager.save({"camera": camera_service.config.as_dict()})
            if not settings_saved:
                return jsonify(report_payload(False, settings_report, "Camera settings applied but global settings were not saved.", config=config, settings=settings)), 500
            report = camera_service.errors.latest() if not ok else None
            return jsonify(report_payload(ok, report, message, config=config, settings=settings, source_of_truth="config/runtime_settings.json:camera"))
        except Exception as exc:
            report = APP_ERRORS.report(PiSDErrorCodes.API_SERVICE_EXCEPTION, f"Camera apply API failed: {exc}", exc=exc)
            return jsonify(report_payload(False, report)), 500

    @app.get("/api/camera/frame.jpg")
    def api_camera_frame():
        try:
            frame, _seq, _timestamp, _bytes = camera_service.get_jpeg_frame_info()
            if frame is None:
                camera_service.start()
                frame, _seq, _timestamp, _bytes = camera_service.wait_for_jpeg_frame(timeout=1.0)
            if frame is None:
                report = camera_service._record(  # internal service helper used to keep status and API code aligned
                    PiSDErrorCodes.CAMERA_NO_FRAME,
                    "No JPEG camera frame is available yet.",
                    context={"path": request.path},
                )
                return jsonify(report_payload(False, report)), 503
            return Response(
                frame,
                mimetype="image/jpeg",
                headers={
                    "Cache-Control": "no-store, max-age=0",
                    "X-PiSD-Frame-Seq": str(_seq),
                    "X-PiSD-Frame-At": str(_timestamp),
                    "X-PiSD-Frame-Bytes": str(_bytes),
                },
            )
        except Exception as exc:
            report = APP_ERRORS.report(PiSDErrorCodes.API_SERVICE_EXCEPTION, f"Camera frame API failed: {exc}", exc=exc)
            return jsonify(report_payload(False, report)), 500

    @app.get("/api/camera/fps-stats")
    def api_camera_fps_stats():
        try:
            return jsonify(ok_payload("Camera FPS statistics loaded.", stats=camera_service.get_fps_stats(), camera=camera_service.get_config()))
        except Exception as exc:
            report = APP_ERRORS.report(PiSDErrorCodes.API_SERVICE_EXCEPTION, f"Camera FPS stats API failed: {exc}", exc=exc)
            return jsonify(report_payload(False, report)), 500

    @app.get("/video_feed")
    def video_feed():
        def _live_preview_interval() -> float:
            try:
                fps = settings_manager.get_camera_live_preview_fps(camera_service.config.live_preview_fps)
            except Exception:
                fps = float(getattr(camera_service.config, "live_preview_fps", 20) or 20)
            fps = max(1.0, min(60.0, fps))
            return 1.0 / fps

        def generate():
            camera_service.start()
            last_seq = None
            last_sent_at = 0.0
            while True:
                frame, seq, _timestamp, _bytes = camera_service.wait_for_jpeg_frame(last_seq=last_seq, timeout=2.0)
                if frame is None:
                    continue
                if last_seq is not None and seq == last_seq:
                    # A stopped camera can immediately return its last JPEG.
                    # Back off instead of spinning while an MJPEG viewer waits
                    # for recovery. Never emit it as a fresh frame.
                    time.sleep(0.05)
                    continue
                last_seq = seq
                now = time.monotonic()
                interval = _live_preview_interval()
                if last_sent_at > 0.0 and (now - last_sent_at) < interval:
                    continue
                last_sent_at = now
                yield (
                    b"--frame\r\n"
                    b"Content-Type: image/jpeg\r\n"
                    + f"X-PiSD-Frame-Seq: {seq}\r\n".encode("ascii")
                    + f"X-PiSD-Frame-Bytes: {_bytes}\r\n".encode("ascii")
                    + f"X-PiSD-Live-Preview-FPS: {1.0 / interval:.0f}\r\n\r\n".encode("ascii")
                    + frame
                    + b"\r\n"
                )

        return Response(
            generate(),
            mimetype="multipart/x-mixed-replace; boundary=frame",
            headers={"Cache-Control": "no-store, max-age=0"},
        )

    @app.get("/api/recording/status")
    def api_recording_status():
        return jsonify(ok_payload("Recording status loaded.",
                                  ai_recording_transition=recording_transition.status(wait=request.args.get("await_ai_finalization") == "1"),
                                  recording=recording_service.status()))

    @app.post("/api/recording/capture")
    def api_recording_capture():
        data, json_error = get_json_payload()
        if json_error is not None:
            return jsonify(report_payload(False, json_error)), 400
        try:
            result = recording_service.capture_once(
                camera_service,
                motor_service,
                label=data.get("label", "manual_capture"),
                overlay_settings=data.get("overlay_settings"),
                command_source=data.get("command_source"),
                ai_status_provider=ai_drive_service.status,
            )
            return jsonify(result), 200 if result.get("ok") else 503
        except Exception as exc:
            report = APP_ERRORS.report(PiSDErrorCodes.API_SERVICE_EXCEPTION, f"Recording capture API failed: {exc}", exc=exc)
            return jsonify(report_payload(False, report)), 500

    @app.post("/api/recording/start")
    def api_recording_start():
        data, json_error = get_json_payload()
        if json_error is not None:
            return jsonify(report_payload(False, json_error)), 400
        try:
            result = recording_transition.start(
                camera_service,
                motor_service,
                label=data.get("label", "manual_drive"),
                fps=data.get("fps", 6),
                overlay_settings=data.get("overlay_settings"),
                command_source=data.get("command_source"),
                ai_status_provider=ai_drive_service.status,
            )
            return jsonify(result), 200 if result.get("ok") else 409
        except Exception as exc:
            report = APP_ERRORS.report(PiSDErrorCodes.API_SERVICE_EXCEPTION, f"Recording start API failed: {exc}", exc=exc)
            return jsonify(report_payload(False, report)), 500

    @app.post("/api/recording/stop")
    def api_recording_stop():
        try:
            result = recording_transition.stop()
            return jsonify(result), 200 if result.get("ok") else 409
        except Exception as exc:
            report = APP_ERRORS.report(PiSDErrorCodes.API_SERVICE_EXCEPTION, f"Recording stop API failed: {exc}", exc=exc)
            return jsonify(report_payload(False, report)), 500

    @app.get("/api/recording/items")
    def api_recording_items():
        try:
            view = request.args.get("view")
            if view == "detail":
                result = recording_service.collection_detail(request.args.get("kind"), request.args.get("id"))
            else:
                result = recording_service.list_collections(catalog=view == "catalog")
            return jsonify(result), 200 if result.get("ok") else 500
        except Exception as exc:
            report = APP_ERRORS.report(PiSDErrorCodes.API_SERVICE_EXCEPTION, f"Recording items API failed: {exc}", exc=exc)
            return jsonify(report_payload(False, report)), 500

    @app.get("/api/recording/download.zip")
    def api_recording_download_zip():
        try:
            kind = request.args.get("kind", "")
            item_id = request.args.get("id", "")
            error_payload, archive_bytes, download_name = recording_service.build_collection_zip(kind, item_id)
            if error_payload is not None:
                return jsonify(error_payload), 404
            return send_file(
                BytesIO(archive_bytes or b""),
                mimetype="application/zip",
                as_attachment=True,
                download_name=download_name or "pisd_recording.zip",
                max_age=0,
            )
        except Exception as exc:
            report = APP_ERRORS.report(PiSDErrorCodes.API_SERVICE_EXCEPTION, f"Recording zip API failed: {exc}", exc=exc)
            return jsonify(report_payload(False, report)), 500

    @app.post("/api/recording/delete")
    def api_recording_delete():
        data, json_error = get_json_payload()
        if json_error is not None:
            return jsonify(report_payload(False, json_error)), 400
        try:
            if data.get("confirm") is not True:
                report = APP_ERRORS.report(
                    PiSDErrorCodes.RECORDING_DELETE_FAILED,
                    "Explicit deletion confirmation required; no recording files were removed.",
                )
                return jsonify(report_payload(False, report)), 400
            result = recording_service.delete_collection(data.get("kind", ""), data.get("id", ""), catalog=data.get("view") == "catalog")
            if result.get("ok"):
                return jsonify(result), 200
            code = result.get("code")
            status = 409 if code == PiSDErrorCodes.RECORDING_DELETE_FAILED else 404
            return jsonify(result), status
        except Exception as exc:
            report = APP_ERRORS.report(PiSDErrorCodes.API_SERVICE_EXCEPTION, f"Recording delete API failed: {exc}", exc=exc)
            return jsonify(report_payload(False, report)), 500

    @app.get("/api/ai/status")
    def api_ai_status():
        return jsonify(ok_payload(
            "AI mode status loaded.",
            **ai_admission_readback(),
            runtime_mode=app.config["pisd_runtime_mode"],
            hardware_requested=bool(hardware_enabled),
            emulator=emulator.status() if emulator is not None else None,
            ai=ai_drive_service.status(),
            safety=ai_drive_service.safety_status(),
            motor=motor_service.status(),
            camera=camera_service.status(),
            settings=settings_manager.get(),
            recording=recording_service.status(),
            ai_recording_transition=recording_transition.status(),
            unified_ai_fault=authority_fence.unified_fault,
            errors=all_errors(limit=8),
            source_of_truth="config/runtime_settings.json",
        ))

    @app.get("/api/ai/models")
    def api_ai_models():
        try:
            return jsonify(ai_drive_service.list_models())
        except Exception as exc:
            report = APP_ERRORS.report(PiSDErrorCodes.API_SERVICE_EXCEPTION, f"AI model list API failed: {exc}", exc=exc)
            return jsonify(report_payload(False, report)), 500

    @app.post("/api/ai/upload-model")
    def api_ai_upload_model():
        try:
            uploaded = request.files.get("model")
            if uploaded is None or not uploaded.filename:
                report = APP_ERRORS.report(
                    PiSDErrorCodes.AI_MODEL_LOAD_FAILED,
                    "No AI model file was uploaded.",
                    severity="warning",
                )
                return jsonify(report_payload(False, report, ai=ai_drive_service.status())), 400
            sidecar = request.files.get("manifest")
            result = ai_drive_service.upload_model(uploaded.filename, uploaded.stream,
                                                   sidecar.stream if sidecar is not None else None)
            return jsonify(result), 201 if result.get("ok") else 400
        except Exception as exc:
            report = APP_ERRORS.report(PiSDErrorCodes.API_SERVICE_EXCEPTION, f"AI upload-model API failed: {exc}", exc=exc)
            return jsonify(report_payload(False, report)), 500

    @app.post("/api/ai/delete-model")
    def api_ai_delete_model():
        data, json_error = get_json_payload()
        if json_error is not None:
            return jsonify(report_payload(False, json_error)), 400
        try:
            if data.get('confirm') is not True:
                return jsonify(ok=False, code=PiSDErrorCodes.API_INVALID_JSON, message='Explicit model deletion confirmation required; no model files were removed.'), 400
            result = ai_drive_service.delete_model(data.get("model_id") or data.get("id") or "")
            if result.get("ok") and result.get("unloaded_selected_model"):
                saved, _, _ = settings_manager.save({"ai_mode": {**(settings_manager.get().get("ai_mode") or {}), "model_id": ""}})
                result["saved"] = saved
                if not saved:
                    result["message"] = "Model deleted, but clearing the saved selection failed."
                result["config_recovery"] = settings_manager.recovery_status()
            return jsonify(result), 200 if result.get("ok") else 404
        except Exception as exc:
            report = APP_ERRORS.report(PiSDErrorCodes.API_SERVICE_EXCEPTION, f"AI delete-model API failed: {exc}", exc=exc)
            return jsonify(report_payload(False, report)), 500

    @app.post("/api/ai/config")
    def api_ai_config():
        data, json_error = get_json_payload()
        if json_error is not None:
            return jsonify(report_payload(False, json_error)), 400
        try:
            # PiSD_0_5_12: motor output enable is a live/session safety choice.
            # Do not persist it into runtime_settings.json or it can reappear armed
            # after a browser reload. AI start still receives enable_motor_output
            # separately and checks it before drive mode starts.
            persisted_ai = dict(data)
            persisted_ai.pop("motor_output_enabled", None)
            current_ai = ai_drive_service.status()
            if current_ai.get("running") and (
                current_ai["settings"].get("output_mode") == "steering_manual_throttle"
                or persisted_ai.get("output_mode") == "steering_manual_throttle"
            ):
                return jsonify(ok=False, message="Stop AI before changing manual-throttle settings."), 409
            ok, settings, report = settings_manager.save({"ai_mode": persisted_ai})
            if not ok:
                return jsonify(report_payload(False, report, "AI settings were not saved.", settings=settings)), 400
            ai_drive_service.apply_settings(settings.get("ai_mode") or {})
            return jsonify(ok_payload("AI mode settings saved.", settings=settings, ai=ai_drive_service.status()))
        except Exception as exc:
            report = APP_ERRORS.report(PiSDErrorCodes.API_SERVICE_EXCEPTION, f"AI config API failed: {exc}", exc=exc)
            return jsonify(report_payload(False, report)), 500

    @app.post("/api/ai/manual-throttle")
    def api_ai_manual_throttle():
        data, json_error = get_json_payload()
        if json_error is not None:
            return jsonify(report_payload(False, json_error)), 400
        admission = manual_throttle_admission(motor_service.status())
        if admission["allowed"] is not True:
            return jsonify(ok=False, message=admission["reason"]), 403
        result = ai_drive_service.set_manual_throttle(data.get("throttle"), motor_service)
        if not result.get("ok") and (result.get("neutral_unconfirmed") or result.get("watchdog_revoked")):
            authority_fence.revoke(reason=result.get("message", "Manual throttle safety fault."), recovery_fault=True)
        return jsonify(result), 200 if result.get("ok") else 409

    @app.post("/api/ai/manual-correction")
    def api_ai_manual_correction():
        data, json_error = get_json_payload()
        if json_error is not None:
            return jsonify(report_payload(False, json_error)), 400
        try:
            result = ai_drive_service.set_manual_correction(
                steering=data.get("steering", 0.0),
                throttle=data.get("throttle", 0.0),
                source=data.get("source", "ai-correction"),
            )
            return jsonify(result), 200 if result.get("ok") else 400
        except Exception as exc:
            report = APP_ERRORS.report(PiSDErrorCodes.API_SERVICE_EXCEPTION, f"AI manual-correction API failed: {exc}", exc=exc)
            return jsonify(report_payload(False, report)), 500

    @app.post("/api/ai/load-model")
    def api_ai_load_model():
        data, json_error = get_json_payload()
        if json_error is not None:
            return jsonify(report_payload(False, json_error)), 400
        try:
            result = ai_drive_service.load_model(data.get("model_id") or data.get("id") or "")
            if result.get("ok"):
                saved, _, _ = settings_manager.save({"ai_mode": {**(settings_manager.get().get("ai_mode") or {}), "model_id": (result.get("ai") or {}).get("model_id", "")}})
                result["saved"] = saved
                if not saved:
                    result["message"] = "Model loaded, but selection was not saved."
                result["config_recovery"] = settings_manager.recovery_status()
            return jsonify(result), 200 if result.get("ok") else 400
        except Exception as exc:
            report = APP_ERRORS.report(PiSDErrorCodes.API_SERVICE_EXCEPTION, f"AI load-model API failed: {exc}", exc=exc)
            return jsonify(report_payload(False, report)), 500

    @app.post("/api/ai/predict-once")
    def api_ai_predict_once():
        try:
            if request.headers.get("X-PiSD-Manual-Visual-Prediction") == "1":
                result = ai_drive_service.manual_visual_prediction(camera_service)
            else:
                result = ai_drive_service.predict_once(camera_service, motor_service, drive=False)
            return jsonify(result), 200 if result.get("ok") else 409
        except Exception as exc:
            report = APP_ERRORS.report(PiSDErrorCodes.API_SERVICE_EXCEPTION, f"AI predict API failed: {exc}", exc=exc)
            return jsonify(report_payload(False, report)), 500

    @app.post("/api/ai/start")
    def api_ai_start():
        data, json_error = get_json_payload()
        if json_error is not None:
            return jsonify(report_payload(False, json_error)), 400
        try:
            requested_drive = str(data.get("mode", "preview")).strip().lower() == "drive"
            unified_drive = (requested_drive and g.pisd_start_ticket[2] is not None
                             and request.headers.get("X-PiSD-Unified-AI") == "1")
            if requested_drive and not recording_transition.ready():
                return jsonify(ok=False, message=recording_transition.status()["message"] or "Finish the previous AI recording first.",
                               ai=ai_drive_service.status()), 409
            # Unified fenced drive selection requires an explicitly loaded model.
            # Preserve the legacy unmarked start contract and visual preview.
            if (g.pisd_start_ticket[2] is not None
                    and str(data.get("mode", "preview")).strip().lower() == "drive"
                    and ai_drive_service.status().get("model_ready") is not True):
                return jsonify(ok=False, message="Load a ready AI model before selecting a driving mode.",
                               ai=ai_drive_service.status()), 409
            # Manual throttle is a new isolated-emulator candidate. Do not
            # activate physical output or an unfenced Classic drive.
            manual_throttle_allowed = (
                manual_throttle_admission(motor_service.status())["allowed"] is True
                and g.pisd_start_ticket[2] is not None
            )
            result = ai_drive_service.start(
                camera_service,
                motor_service,
                mode=data.get("mode", "preview"),
                safety_ack=data.get("safety_ack", False),
                enable_motor_output=data.get("enable_motor_output", False),
                commit_guard=lambda: authority_fence.start_guard(g.pisd_start_ticket, unified=unified_drive,
                                                                drive=requested_drive),
                allow_manual_throttle=manual_throttle_allowed,
                **({"unified_drive": True} if unified_drive else {}),
            )
            return jsonify(result), 200 if result.get("ok") else 409
        except Exception as exc:
            report = APP_ERRORS.report(PiSDErrorCodes.API_SERVICE_EXCEPTION, f"AI start API failed: {exc}", exc=exc)
            return jsonify(report_payload(False, report)), 500

    @app.post("/api/ai/stop")
    def api_ai_stop():
        try:
            result = ai_drive_service.stop(motor_service, stop_motors=True)
            return jsonify(result), 200 if result.get("ok") else 500
        except Exception as exc:
            report = APP_ERRORS.report(PiSDErrorCodes.API_SERVICE_EXCEPTION, f"AI stop API failed: {exc}", exc=exc)
            return jsonify(report_payload(False, report)), 500

    @app.get("/api/motor/config")
    def api_motor_config():
        return jsonify(ok_payload("Motor config loaded.", config=motor_service.get_config()))

    @app.post("/api/motor/apply")
    def api_motor_apply():
        data, json_error = get_json_payload()
        if json_error is not None:
            return jsonify(report_payload(False, json_error)), 400
        try:
            config = motor_service.apply_settings(data)
            saved, settings, save_report = settings_manager.save({"motor": motor_service.config.as_dict()})
            if not saved:
                return jsonify(report_payload(False, save_report, "Motor settings applied but not saved.", config=config, settings=settings, saved=False, config_recovery=settings_manager.recovery_status())), 500
            report = motor_service.errors.latest() if motor_service.last_error else None
            return jsonify(report_payload(True, report, "Motor settings applied.", config=config, settings=settings, saved=True, config_recovery=settings_manager.recovery_status()))
        except Exception as exc:
            report = APP_ERRORS.report(PiSDErrorCodes.API_SERVICE_EXCEPTION, f"Motor apply API failed: {exc}", exc=exc)
            return jsonify(report_payload(False, report)), 500

    @app.post("/api/motor/test-channel")
    def api_motor_test_channel():
        data, json_error = get_json_payload()
        if json_error is not None:
            return jsonify(report_payload(False, json_error)), 400
        try:
            if ai_drive_service.safety_status()["latched"]:
                return jsonify({"ok": False, "message": "Camera fault latched; rearm before motor testing.", "safety": ai_drive_service.safety_status()}), 423
            if motor_service.hardware_enabled and data.get("enable_motor_output") is not True:
                report = motor_service.errors.report(
                    PiSDErrorCodes.MOTOR_TEST_UNARMED,
                    "Motor channel test refused because enable_motor_output was not true.",
                    context={"path": request.path},
                )
                return jsonify(report_payload(False, report, motor=motor_service.status())), 403
            result = motor_service.test_motor_channel(
                side=data.get("side", ""),
                direction=data.get("direction", 1),
                speed=data.get("speed", 0.2),
                duration=data.get("duration", 0.35),
                apply_config_direction=bool(data.get("apply_config_direction", False)),
            )
            status_code = 200 if result.get("ok") else 400
            return jsonify(result), status_code
        except Exception as exc:
            report = APP_ERRORS.report(PiSDErrorCodes.API_SERVICE_EXCEPTION, f"Motor channel test API failed: {exc}", exc=exc)
            return jsonify(report_payload(False, report, motor=motor_service.status())), 500

    @app.post("/api/motor/tune-run")
    def api_motor_tune_run():
        data, json_error = get_json_payload()
        if json_error is not None:
            return jsonify(report_payload(False, json_error)), 400
        try:
            requested_steering = clamp_float(data.get("steering", 0.0), -1.0, 1.0, 0.0)
            requested_throttle = clamp_float(data.get("throttle", 0.0), -1.0, 1.0, 0.0)
            duration_s = clamp_float(data.get("duration", 0.75), 0.05, 10.0, 0.75)
            if ai_drive_service.safety_status()["latched"]:
                return jsonify({"ok": False, "message": "Camera fault latched; rearm before motor tuning.", "safety": ai_drive_service.safety_status()}), 423
            if motor_service.hardware_enabled and (abs(requested_steering) > 1e-6 or abs(requested_throttle) > 1e-6):
                if data.get("safety_ack") is not True or data.get("enable_motor_output") is not True:
                    report = motor_service.errors.report(
                        PiSDErrorCodes.MOTOR_TEST_UNARMED,
                        "Motor tuning run refused because safety_ack and enable_motor_output are required when hardware motor output is enabled.",
                        severity="warning",
                        context={"path": request.path},
                    )
                    return jsonify(report_payload(False, report, motor=motor_service.status())), 403
            ai_drive_service.stop(motor_service, stop_motors=False)
            result = motor_service.run_timed_drive(
                steering=requested_steering,
                throttle=requested_throttle,
                duration=duration_s,
                label=data.get("label", "motor_tuning_drive"),
            )
            report = motor_service.errors.latest() if motor_service.last_error else None
            succeeded = result.get("ok") is True
            return jsonify(report_payload(succeeded, report, result.get("message", "Timed tuning drive completed."), tuning=result, motor=motor_service.status())), 200 if succeeded else 503
        except Exception as exc:
            motor_service.stop()
            report = APP_ERRORS.report(PiSDErrorCodes.API_SERVICE_EXCEPTION, f"Motor tuning run API failed: {exc}", exc=exc)
            return jsonify(report_payload(False, report, motor=motor_service.status())), 500

    @app.post("/api/control/manual")
    def api_control_manual():
        data, json_error = get_json_payload()
        if json_error is not None:
            return jsonify(report_payload(False, json_error)), 400
        try:
            requested_steering = clamp_float(data.get("steering", 0.0), -1.0, 1.0, 0.0)
            requested_throttle = clamp_float(data.get("throttle", 0.0), -1.0, 1.0, 0.0)
            if ai_drive_service.safety_status()["latched"] and (abs(requested_steering) > 1e-6 or abs(requested_throttle) > 1e-6):
                return jsonify({"ok": False, "message": "Camera fault latched; rearm before manual movement.", "safety": ai_drive_service.safety_status()}), 423
            if motor_service.hardware_enabled and (abs(requested_steering) > 1e-6 or abs(requested_throttle) > 1e-6):
                if data.get("safety_ack") is not True or data.get("enable_motor_output") is not True:
                    report = motor_service.errors.report(
                        PiSDErrorCodes.MOTOR_TEST_UNARMED,
                        "Manual drive refused because safety_ack and enable_motor_output are required when hardware motor output is enabled.",
                        severity="warning",
                        context={"path": request.path},
                    )
                    return jsonify(report_payload(False, report, motor=motor_service.status())), 403

            manual_settings = (settings_manager.get().get("manual_drive") or {})
            speed_limit = clamp_float(manual_settings.get("max_speed_limit", 1.0), 0.0, 1.0, 1.0)
            safe_throttle = max(-speed_limit, min(speed_limit, requested_throttle))

            ai_manual_override = ai_drive_service.keep_preview_for_manual_override(
                motor_service,
                stop_motors=False,
                reason=data.get("source", "manual_control"),
            )
            # steer_mix is intentionally not accepted as a Manual Drive policy
            # override here. MotorService will use the saved motor.steer_mix so
            # motor calibration remains the single source of truth.
            left, right, lease_id = motor_service.update_manual(
                steering=requested_steering,
                throttle=safe_throttle,
                control_source="manual_assist" if isinstance(data.get("ai_assist"), dict) and data.get("ai_assist") else "manual",
            )
            report = motor_service.errors.latest() if motor_service.last_error else None
            motor_status = motor_service.status()
            return jsonify(report_payload(
                True,
                report,
                "Manual motor command applied.",
                left=left,
                right=right,
                left_intended=motor_status.get("last_intended_left", left),
                right_intended=motor_status.get("last_intended_right", right),
                left_hardware=left,
                right_hardware=right,
                motor=motor_status,
                manual_speed_limit=speed_limit,
                manual_lease_id=lease_id,
                ai=ai_drive_service.status(),
                ai_manual_override=ai_manual_override.get("manual_override", {}),
                ai_assist=data.get("ai_assist") if isinstance(data.get("ai_assist"), dict) else {},
            ))
        except Exception as exc:
            report = APP_ERRORS.report(PiSDErrorCodes.API_SERVICE_EXCEPTION, f"Manual control API failed: {exc}", exc=exc)
            return jsonify(report_payload(False, report, motor=motor_service.status())), 500

    @app.post("/api/control/heartbeat")
    def api_control_heartbeat():
        data, json_error = get_json_payload()
        if json_error is not None:
            return jsonify(report_payload(False, json_error)), 400
        if not motor_service.renew_manual_lease(data.get("lease_id")):
            return jsonify({"ok": False, "code": PiSDErrorCodes.MOTOR_LEASE_EXPIRED,
                            "message": "Manual command lease ended; new operator input required."}), 409
        return jsonify(ok_payload("Manual lease renewed."))

    @app.post("/api/control/stop")
    def api_control_stop():
        data, json_error = get_json_payload()
        if json_error is not None:
            return jsonify(report_payload(False, json_error)), 400
        try:
            keep_ai_preview = bool(data.get("keep_ai_preview", False))
            if keep_ai_preview:
                # Prevent AI drive from resuming motion after a preview-preserving STOP.
                ai_result = ai_drive_service.keep_preview_for_manual_override(
                    motor_service, stop_motors=False, reason="control_stop")
                message = "Motors stopped; AI preview kept."
            else:
                ai_result = ai_drive_service.stop(motor_service, stop_motors=True)
                message = "Motors stopped."
            stopped = motor_service.stop()
            fields = {"motor": motor_service.status(), "ai": ai_drive_service.status(),
                      "keep_ai_preview": keep_ai_preview}
            if not stopped:
                report = motor_service.errors.latest()
                return jsonify(report_payload(False, report, "Motor stop was not confirmed.", **fields)), 503
            if not ai_result.get("ok"):
                return jsonify({**ai_result, **fields}), 503
            # Previous motor errors remain visible in diagnostic history, but must
            # not be misrepresented as this successful STOP's operation result.
            return jsonify(report_payload(True, None, message, **fields))
        except Exception as exc:
            report = APP_ERRORS.report(PiSDErrorCodes.API_SERVICE_EXCEPTION, f"Motor stop API failed: {exc}", exc=exc)
            return jsonify(report_payload(False, report)), 500

    @app.post("/logout")
    def pisd_logout():
        from flask import redirect, session
        if not app.config["PISD_TOKEN_REQUIRED"]:
            return redirect("/")
        # Signing out must not abandon a running autonomous drive. Use the
        # existing STOP endpoint without clearing its safety latch.
        response = app.make_response(api_control_stop())
        payload = response.get_json(silent=True) or {}
        if not response.status_code == 200 or payload.get("ok") is not True:
            return response
        session.clear()
        return redirect("/login", code=303)

    @app.errorhandler(404)
    def api_not_found(_exc):
        report = APP_ERRORS.report(PiSDErrorCodes.API_NOT_FOUND, f"Route not found: {request.path}", context={"path": request.path})
        return jsonify(report_payload(False, report)), 404

    @app.errorhandler(Exception)
    def api_unhandled(exc):
        report = APP_ERRORS.report(PiSDErrorCodes.API_UNHANDLED_EXCEPTION, f"Unhandled API exception: {exc}", exc=exc)
        return jsonify(report_payload(False, report)), 500

    @app.teardown_appcontext
    def cleanup(_exc):
        # Do not close on every request; Flask calls teardown after requests. Cleanup is handled by atexit.
        return None

    return app
