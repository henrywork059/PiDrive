"""Create a source-bound, hardware-free index for the V17 design evidence.

This does not decide visual/design acceptance. It validates the evidence
bundle emitted by the registered frame-browser suite so an owner can review
the real screenshots and reports against D01-D10.
"""

from __future__ import annotations

import hashlib
import json
import zipfile
from pathlib import Path

from PIL import Image


REPORTS = (
    "v17-m0-baseline.json",
    "v17-m01-shell.json",
    "v17-m01-settings-classic-transition.json",
    "v17-m01-comparison.json",
    "v17-m02-authority.json",
    "v17-m03-capture.json",
    "v17-m04-settings.json",
    "v17-m05-calibration.json",
    "v17-m06-physical.json",
    "v17-rs09-exceptional.json",
)
REPORTS_WITH_SOURCE_ASSERTION_INSTEAD_OF_FLAG = {"v17-m0-baseline.json"}

DECISION_EVIDENCE = {
    "D01": {
        "reports": ["v17-m0-baseline.json", "v17-m01-shell.json", "v17-m01-comparison.json"],
        "review_focus": "Matched baseline/current camera geometry, contain fit, overlay registration, scrolling and narrow layouts.",
    },
    "D02": {
        "reports": ["v17-m01-shell.json", "v17-m01-settings-classic-transition.json", "v17-m04-settings.json"],
        "review_focus": "Manual/AI navigation, Classic fallback, retained advanced destinations and return paths.",
    },
    "D03": {
        "reports": ["v17-m02-authority.json", "v17-m01-comparison.json", "v17-rs09-exceptional.json"],
        "review_focus": "Joystick and STOP placement, neutral output, release/transition and responsive hit targets.",
    },
    "D04": {
        "reports": ["v17-m02-authority.json", "v17-m01-shell.json"],
        "review_focus": "Authority ownership, safe standby/start/stop, refusal and neutral recovery behavior.",
    },
    "D05": {
        "reports": ["v17-m01-shell.json", "v17-m03-capture.json"],
        "coverage_status": "PARTIAL",
        "review_focus": "These reports support guide-toggle visibility and Manual capture labels only; they do not qualify source, reverse, stale, or prediction-geometry semantics.",
        "required_external_artifacts": [
            "v17-m02-browser-authority.json",
            "v17-m03-active-ai.json",
            "v17-m03-active-ai-recording.zip",
        ],
        "external_artifact_limit": "AI/replay workflow artifacts are produced separately and are absent from this frame-browser index. Review them for confirmed-command versus raw-prediction source, reverse/stale suppression, geometry semantics, and AI-origin recording labels.",
    },
    "D06": {
        "reports": ["v17-m03-capture.json", "v17-m01-comparison.json"],
        "review_focus": "Recording status and timer, error/recovery, download archive, responsive capture controls.",
    },
    "D07": {
        "reports": ["v17-m04-settings.json", "v17-m05-calibration.json", "v17-m06-physical.json"],
        "review_focus": "Settings categories, persisted draft behavior, calibration and advanced feature access.",
    },
    "D08": {
        "reports": ["v17-m02-authority.json", "v17-m01-settings-classic-transition.json", "v17-m04-settings.json"],
        "review_focus": "Visible STOP, acknowledged neutral transition, settings lock and failure/retry behavior.",
    },
    "D09": {
        "reports": ["v17-m01-shell.json", "v17-m01-comparison.json", "v17-m04-settings.json", "v17-rs09-exceptional.json"],
        "review_focus": "Theme, contrast, focus, readable controls and responsive density in actual captures.",
    },
    "D10": {
        "reports": ["v17-m01-shell.json", "v17-m02-authority.json", "v17-m03-capture.json", "v17-m04-settings.json"],
        "review_focus": "Integrated Manual/AI, capture, Settings/Classic, restart and return-navigation workflows.",
    },
}


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _walk(value):
    if isinstance(value, dict):
        yield value
        for child in value.values():
            yield from _walk(child)
    elif isinstance(value, list):
        for child in value:
            yield from _walk(child)


def _validate_report_errors(name: str, report: dict) -> None:
    for node in _walk(report):
        if node.get("failure"):
            raise AssertionError(f"{name} contains a failure: {node['failure']}")
        for key in ("errors", "page_errors"):
            errors = node.get(key)
            if errors:
                raise AssertionError(f"{name} contains {key}: {errors}")


def _reported_hashes(report: dict):
    """Yield artifact hashes used by live M0-M6 report schemas."""
    for node in _walk(report):
        # Some separately emitted AI/replay reports store screenshots as
        # {"filename.png": "<sha256>"}; keep this generic for any report.
        screenshots = node.get("screenshots")
        if isinstance(screenshots, dict):
            for file_name, digest in screenshots.items():
                if isinstance(file_name, str) and Path(file_name).suffix.lower() == ".png" and isinstance(digest, str):
                    yield file_name, digest

        files = [
            value
            for key, value in node.items()
            if key.lower() in {"file", "screenshot", "path", "zip_file"}
            and isinstance(value, str)
        ]
        hashes = [
            value
            for key, value in node.items()
            if key.lower().endswith("sha256") and isinstance(value, str)
        ]
        for file_name in files:
            if Path(file_name).suffix.lower() in {".png", ".zip"}:
                for digest in hashes:
                    yield file_name, digest


def _verify_reported_hashes(report_name: str, report: dict, root: Path) -> None:
    for referenced_name, expected_digest in _reported_hashes(report):
        candidate = root / referenced_name
        if not candidate.is_file():
            candidate = root / Path(referenced_name).name
        if not candidate.is_file():
            raise AssertionError(f"{report_name} references missing artifact {referenced_name}")
        if _sha256(candidate) != expected_digest:
            raise AssertionError(f"{report_name} SHA-256 mismatch for {referenced_name}")


def build_evidence_index(output_dir, expected_revision: str, hardware_enabled: bool = False) -> dict:
    """Validate a complete registered V17 frame-browser evidence directory."""
    root = Path(output_dir)
    if not expected_revision:
        raise AssertionError("An exact evidence revision is required")
    if hardware_enabled:
        raise AssertionError("V17 evidence capture must remain hardware-disabled")

    reports = {}
    for name in REPORTS:
        path = root / name
        if not path.is_file():
            raise AssertionError(f"Required design-evidence report is missing: {name}")
        report = json.loads(path.read_text(encoding="utf-8"))
        if report.get("revision") != expected_revision:
            raise AssertionError(
                f"{name} revision {report.get('revision')!r} does not match {expected_revision!r}"
            )
        if "hardware_enabled" not in report:
            if name not in REPORTS_WITH_SOURCE_ASSERTION_INSTEAD_OF_FLAG:
                raise AssertionError(f"{name} is missing hardware_enabled")
            if "virtual hardware only" not in report.get("scope", "").lower():
                raise AssertionError(f"{name} is missing its virtual-only scope")
        elif report["hardware_enabled"] is not False:
            raise AssertionError(f"{name} says hardware is enabled")
        _validate_report_errors(name, report)
        reports[name] = report

    pngs = []
    for path in sorted(root.rglob("*.png")):
        with Image.open(path) as image:
            if image.format != "PNG":
                raise AssertionError(f"Screenshot is not a PNG: {path.name} ({image.format})")
            image.verify()
        with Image.open(path) as image:
            width, height = image.size
            if width < 1 or height < 1:
                raise AssertionError(f"Invalid PNG dimensions: {path.name}: {image.size}")
        pngs.append({"file": path.relative_to(root).as_posix(), "sha256": _sha256(path), "dimensions": [width, height]})
    if not pngs:
        raise AssertionError("No screenshot images were produced")

    zip_archives = []
    for path in sorted(root.rglob("*.zip")):
        with zipfile.ZipFile(path) as archive:
            bad_member = archive.testzip()
            if bad_member is not None:
                raise AssertionError(f"Corrupt ZIP member in {path.name}: {bad_member}")
            names = archive.namelist()
        zip_archives.append({
            "file": path.relative_to(root).as_posix(),
            "sha256": _sha256(path),
            "zip_crc": "PASS",
            "member_count": len(names),
            "members": names,
        })

    for report_name, report in reports.items():
        _verify_reported_hashes(report_name, report, root)

    indexed_reports = {name for name in reports}
    for decision, mapping in DECISION_EVIDENCE.items():
        missing = set(mapping["reports"]) - indexed_reports
        if missing:
            raise AssertionError(f"{decision} evidence references missing reports: {sorted(missing)}")

    return {
        "revision": expected_revision,
        "scope": "Registered virtual frame-browser evidence index; not owner design acceptance or physical qualification.",
        "hardware_enabled": False,
        "report_count": len(reports),
        "reports": [
            {"file": name, "sha256": _sha256(root / name), "revision": report["revision"]}
            for name, report in reports.items()
        ],
        "screenshots": pngs,
        "screenshot_count": len(pngs),
        "zip_archives": zip_archives,
        "decisions": {
            decision: {
                **mapping,
                "automated_evidence": mapping.get("coverage_status", "INDEXED"),
                "design_acceptance": "OPEN",
                "owner_acceptance": "OPEN",
            }
            for decision, mapping in DECISION_EVIDENCE.items()
        },
        "acceptance_limits": [
            "The index verifies artifact existence, source binding, image decoding, and ZIP CRC; it does not interpret pixels or mark a design decision PASS.",
            "D01-D10 need owner review against the approved design and matched viewport/state; software evidence is separate.",
            "Hardware and release qualification are separate gates.",
        ],
    }


def write_evidence_index(output_dir, expected_revision: str, hardware_enabled: bool = False) -> Path:
    root = Path(output_dir)
    index = build_evidence_index(root, expected_revision, hardware_enabled)
    target = root / "v17-dc5-evidence-index.json"
    target.write_text(json.dumps(index, indent=2) + "\n", encoding="utf-8")
    return target
