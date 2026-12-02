"""AI06 passive Pi camera/model timing only; never constructs a motor or starts driving."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import platform
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def collect_samples(camera, ai, rate, count, rows):
    if not math.isfinite(rate) or not 1 <= rate <= 60 or not 1 <= count <= 600:
        raise ValueError("Invalid measurement rate or count.")
    period_ns = round(1_000_000_000 / rate)
    due, previous = time.monotonic_ns(), 0
    for index in range(count):
        if camera.backend != "picamera2" or not camera.running:
            raise RuntimeError("Physical camera unavailable; simulation is not evidence.")
        delay = (due - time.monotonic_ns()) / 1e9
        if delay > 0:
            time.sleep(delay)
        begin = time.monotonic_ns()
        frame, seq, _, size = camera.wait_for_jpeg_frame(previous, timeout=3.0)
        observed = time.monotonic_ns()
        row = {"index": index, "scheduled_ns": due, "started_ns": begin,
               "frame_observed_ns": observed, "frame_seq": seq, "frame_bytes": size}
        rows.append(row)
        if (camera.backend != "picamera2" or not camera.running or not frame
                or seq <= previous or size != len(frame)):
            raise RuntimeError("Fresh physical JPEG frame not confirmed.")
        row["inference_started_ns"] = time.monotonic_ns()
        prediction = ai._predict_from_jpeg(frame)
        row["inference_finished_ns"] = time.monotonic_ns()
        if len(prediction) != 2 or not all(math.isfinite(float(v)) for v in prediction):
            raise RuntimeError("Nonfinite or invalid steering-control model output.")
        row["complete"] = True
        previous = seq
        due = begin + period_ns  # no catch-up bursts after overruns


def run(args, report):
    root = Path(__file__).resolve().parents[1]
    repo = root.parent
    sys.path.insert(0, str(root))
    from pisd import __version__
    from pisd.core.model_manifest import manifest_path
    from pisd.core.settings_manager import SettingsManager
    from pisd.services.ai_drive_service import AIDriveService
    from pisd.services.camera_service import CameraService

    def git(*options):
        return subprocess.check_output(["git", "-C", str(repo), *options], text=True).strip()

    if platform.machine().lower() not in ("aarch64", "arm64", "armv7l", "armv6l"):
        raise RuntimeError("ARM target measurement only.")
    report.update(source_revision=git("rev-parse", "HEAD"),
                  source_tree=git("rev-parse", "HEAD^{tree}"), version=__version__)
    paths = ["PiSD/pisd", "PiSD/scripts/measure_physical_ai_timing.py"]
    if git("status", "--porcelain", "--", *paths):
        raise RuntimeError("Modified or untracked PiSD source; use the exact candidate checkout.")
    model = args.model.resolve(strict=True)
    sidecar = manifest_path(model)
    if model.suffix.lower() not in (".tflite", ".keras") or not sidecar.is_file():
        raise ValueError("Use the intended steering-control .tflite/.keras and its manifest.")
    defaults = root / "config" / "defaults.json"
    config = args.settings.resolve(strict=True)
    with tempfile.TemporaryDirectory(prefix="pisd-passive-ai06-") as directory:
        work = Path(directory)
        models = work / "models"
        models.mkdir()
        copies = [(model, models / model.name), (sidecar, models / sidecar.name),
                  (config, work / "runtime_settings.json"), (defaults, work / "defaults.json")]
        hashes = {}
        for source, target in copies:
            shutil.copyfile(source, target)
            copied = digest(target)
            if copied != digest(source):
                raise RuntimeError("Input changed while taking diagnostic snapshot.")
            hashes[target.name] = copied
        report["input_sha256"] = hashes
        defaults_data = json.loads((work / "defaults.json").read_text(encoding="utf-8"))
        if not isinstance(defaults_data, dict):
            raise ValueError("Invalid defaults object.")
        manager = SettingsManager(work / "runtime_settings.json", defaults_data)
        if manager.recovery_status().get("warning") or manager.recovery_status().get("write_blocked"):
            raise RuntimeError("Runtime settings could not be read without recovery.")
        settings = manager.get()
        ai = AIDriveService(work, settings.get("ai_mode", {}))
        camera = None
        try:
            start = time.monotonic_ns()
            loaded = ai.load_model(model.name)
            report["model_load_ns"] = time.monotonic_ns() - start
            if loaded.get("ok") is not True:
                raise RuntimeError(loaded.get("message", "Model load failed."))
            status = ai.status()
            if status.get("model_ready") is not True or status.get("model_manifest") is None:
                raise RuntimeError("Validated model and manifest required.")
            rate = float(status["settings"]["update_hz"])
            report.update(backend=status["backend_detail"], input_size=status["input_size"],
                          update_hz=rate, requested_samples=args.samples)
            camera = CameraService(settings.get("camera", {}), hardware_enabled=True)
            report["camera_config"] = camera.get_config()
            ok, reason = camera.start()
            if not ok or camera.backend != "picamera2":
                raise RuntimeError("Physical Picamera2 unavailable: " + reason)
            collect_samples(camera, ai, rate, args.samples, report["samples"])
        finally:
            try:
                if camera is not None:
                    camera.stop()
            finally:
                ai.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--settings", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--samples", type=int, choices=range(30, 601), default=120, metavar="30..600")
    parser.add_argument("--stationary-camera-only", action="store_true", required=True,
                        help="Confirm normal runtime is stopped and separate stationary camera-only measurement is authorized.")
    args = parser.parse_args()
    report = {"schema": 1, "measurement_only": True, "motor_service_constructed": False,
              "production_deadline_selected": False, "physical_output_measured": False,
              "platform": platform.platform(), "python": sys.version, "samples": [],
              "status": "failed"}
    with args.output.open("x", encoding="utf-8") as output:
        try:
            run(args, report)
            report["status"] = "measurement_complete_not_qualification"
        except BaseException as exc:
            report["error"] = repr(exc)
            raise
        finally:
            json.dump(report, output, indent=2, allow_nan=False)
            output.write("\n")


if __name__ == "__main__":
    main()
