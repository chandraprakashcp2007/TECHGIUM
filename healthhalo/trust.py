"""TrustCore: how reliable is this recording, dimension by dimension, and what cannot be known."""

from __future__ import annotations

import numpy as np

from healthhalo.quality import CHECKS, Finding
from healthhalo.telemetry import Telemetry

TRAINED_C_RATE = 0.5
C_RATE_TOLERANCE = 0.25  # relative; an engineering choice, wide enough for a 20% gain fault

DIMENSIONS = {
    "Completeness": ("missing", "gap"),
    "Timing": ("interval", "timestamps"),
    "Stuck sensor": ("stuck",),
    "Noise and spikes": ("noise_v", "noise_i", "jump_v", "jump_i"),
    "Voltage and charge agreement": ("shape",),
    "Current calibration": ("level_i", "drift_i"),
}
BLIND_SPOTS = (
    "A constant current error or a wrong current scale looks normal without a reference.",
    "A constant voltage offset or slow voltage drift looks normal in one recording.",
)


def c_rate(tel: Telemetry, rated_ah: float) -> float:
    i = tel.i[np.isfinite(tel.i)]
    return float(np.median(np.abs(i)) / rated_ah) if len(i) else float("nan")


def within_scope(tel: Telemetry, rated_ah: float) -> bool:
    """The model was trained on C/2 discharges only."""
    return bool(abs(c_rate(tel, rated_ah) / TRAINED_C_RATE - 1) <= C_RATE_TOLERANCE)


def reliability(findings: list[Finding], *, reference_used: bool) -> dict:
    """Pass, warning, fail or not checked for each dimension. There is no invented total score."""
    by_check = {f.check: f for f in findings}
    out = []
    for name, checks in DIMENSIONS.items():
        hits = [by_check[c] for c in checks if c in by_check]
        if all(CHECKS[c].needs_reference for c in checks) and not reference_used:
            status, detail = "NOT CHECKED", "Needs an independent current reference."
        elif any(f.severity == "ABSTAIN" for f in hits):
            status = "FAIL"
            detail = " ".join(CHECKS[f.check].explains for f in hits)
        elif hits:
            status, detail = "WARNING", " ".join(CHECKS[f.check].explains for f in hits)
        else:
            status, detail = "PASS", "Within the range seen in clean recordings."
        out.append({"name": name, "status": status, "detail": detail})
    order = ("FAIL", "WARNING", "PASS")
    seen = {d["status"] for d in out}
    overall = next(s for s in order if s in seen or s == "PASS")
    return {
        "overall": {"FAIL": "UNRELIABLE", "WARNING": "DOUBTFUL", "PASS": "NO FAULT FOUND"}[overall],
        "dimensions": out,
        "blind_spots": [] if reference_used else list(BLIND_SPOTS),
    }
