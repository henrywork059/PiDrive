"""Experimental visual-only calibration schema. No motor, camera or GPIO access.

Canonical distances: metres; angles: degrees; optical centre Y and opacity:
fractions of the image height and full opacity respectively.
"""
import math

VERSION = 1
# Default, minimum, maximum. Bounds describe the supported numerical preview
# domain, not a measured vehicle or an approved physical acceptance threshold.
PARAMETERS = {
    "camera_height": (.22, .01, 3.0),
    "pitch": (10., -45., 80.),
    "horizontal_fov": (80., 10., 150.),
    "forward_offset": (.10, -2., 2.),
    "optical_y": (.5, 0., 1.),
    "wheel_track": (.20, .02, 3.),
    "corridor_width": (.18, .01, 3.),
    "turn_correction": (1., .05, 5.),
    "maximum_speed": (.8, .01, 5.),
    "lookahead": (2., .05, 10.),
    "opacity": (.85, 0., 1.),
}
DEFAULT_PHYSICAL_OVERLAY = {"schema_version": VERSION, "engine": "legacy",
                            **{k: v[0] for k, v in PARAMETERS.items()}}

def normalise_physical(value):
    # Retain unknown keys and unknown future schema versions without interpreting
    # them as V1. A future profile is always rendered as unavailable.
    source = dict(value) if isinstance(value, dict) else {}
    if source.get("schema_version", VERSION) != VERSION:
        return {**DEFAULT_PHYSICAL_OVERLAY, **source, "engine": "legacy"}
    out = {**DEFAULT_PHYSICAL_OVERLAY, **source, "schema_version": VERSION}
    if out["engine"] not in ("legacy", "physical_v1"):
        out["engine"] = "legacy"
    for key, (default, low, high) in PARAMETERS.items():
        v = out[key]
        try:
            if type(v) not in (int, float) or not math.isfinite(v) or not low <= v <= high:
                out[key] = default
        except (OverflowError, TypeError):
            out[key] = default
    return out
