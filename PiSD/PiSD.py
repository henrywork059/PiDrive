#!/usr/bin/env python3
"""PiSD main launcher.

PiSD is a clean sandbox for rebuilding and testing PiServer-style GUI and
runtime functions without modifying the existing PiServer component.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from pisd.app import create_app, load_defaults  # noqa: E402
from pisd.core.access_control import validate_bind_host  # noqa: E402
from pisd.core.errors import ErrorReporter, PiSDErrorCodes  # noqa: E402
from pisd.services.camera_service import CameraService  # noqa: E402
from pisd.services.motor_service import MotorService  # noqa: E402


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run the PiSD hardware-service sandbox.")
    parser.add_argument("--host", default="127.0.0.1", help="Host to bind. LAN binding requires PISD_ACCESS_TOKEN (32+ characters) or PISD_OPERATOR_PIN (four digits).")
    parser.add_argument("--port", type=int, default=5050, help="Port to bind.")
    parser.add_argument(
        "--hardware",
        action="store_true",
        help="Enable Raspberry Pi hardware adapters when Picamera2/RPi.GPIO are available. Default is safe simulation.",
    )
    parser.add_argument(
        "--experimental-physical-overlay",
        action="store_true",
        help="Enable an explicitly selected unvalidated visual overlay preview in hardware mode; does not authorize motor output.",
    )
    parser.add_argument(
        "--status-only",
        action="store_true",
        help="Print service status JSON and exit without starting Flask.",
    )
    parser.add_argument("--report-ready", action="store_true", help="Report read-only HTTP startup readiness on loopback; does not authorize driving.")
    parser.add_argument("--diagnostics-only", action="store_true",
                        help="Start stationary Settings Diagnostics without driving routes or physical motor hardware.")
    parser.add_argument("--diagnostics-physical-camera", action="store_true",
                        help="Use only the physical camera in diagnostics-only mode; no motor hardware.")
    return parser.parse_args(argv)


def build_status_for_cli(hardware_enabled: bool) -> dict:
    defaults = load_defaults()
    camera = CameraService(defaults.get("camera"), hardware_enabled=hardware_enabled)
    motor = MotorService(defaults.get("motor"), hardware_enabled=hardware_enabled)
    try:
        return {
            "app": "PiSD",
            "code": PiSDErrorCodes.OK,
            "mode": "hardware" if hardware_enabled else "simulation",
            "camera": camera.status(),
            "motor": motor.status(),
        }
    finally:
        motor.close()
        camera.stop()


def main(argv: list[str] | None = None) -> int:
    args = parse_args(sys.argv[1:] if argv is None else argv)

    if ((args.diagnostics_physical_camera and not args.diagnostics_only)
            or (args.diagnostics_only and (args.hardware or args.status_only or args.experimental_physical_overlay))):
        print("Diagnostics-only is mutually exclusive with hardware driving, status-only and experimental overlay.", file=sys.stderr)
        return 2

    if args.experimental_physical_overlay and (not args.hardware or args.status_only):
        print("Experimental physical overlay preview requires --hardware in web server mode.", file=sys.stderr)
        return 2

    if args.report_ready and (args.status_only or args.diagnostics_only or args.host != "127.0.0.1"):
        print("--report-ready requires ordinary web server mode on 127.0.0.1.", file=sys.stderr)
        return 2

    if args.status_only:
        print(json.dumps(build_status_for_cli(args.hardware), indent=2))
        return 0

    try:
        validate_bind_host(args.host)
        app = create_app(hardware_enabled=args.hardware, experimental_physical_overlay=args.experimental_physical_overlay,
                         diagnostics_only=args.diagnostics_only, diagnostics_physical_camera=args.diagnostics_physical_camera)
    except RuntimeError as exc:
        reporter = ErrorReporter("launcher")
        report = reporter.report(PiSDErrorCodes.APP_STARTUP_FAILED, f"PiSD startup failed: {exc}", exc=exc)
        print(f"[PiSD] {report.code}: {report.message}", file=sys.stderr)
        print("[PiSD] You can still check service wiring with: python PiSD.py --status-only")
        return 2

    mode = "diagnostics-only" if args.diagnostics_only else ("hardware-enabled" if args.hardware else "simulation-safe")
    print(f"[PiSD] Starting {mode} web sandbox at http://{args.host}:{args.port}")
    if args.report_ready:
        from pisd.core.launch_readiness import serve_with_readiness
        serve_with_readiness(app, args.host, args.port, hardware_requested=args.hardware)
    else:
        app.run(host=args.host, port=args.port, debug=False, threaded=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
