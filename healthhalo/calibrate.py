"""Fit reference = gain * sensor + offset from meter readings and show what error remains.

Input CSV: quantity,reference,sensor,reference_uncertainty
quantity is voltage_mv or current_ma. The last column is the meter's own standard uncertainty.
"""

from __future__ import annotations

import csv
from pathlib import Path

import numpy as np

FIRMWARE = {
    "voltage_mv": ("VOLT_GAIN", "VOLT_OFFSET_MV"),
    "current_ma": ("AMP_GAIN", "AMP_OFFSET_MA"),
}


def fit(reference: np.ndarray, sensor: np.ndarray, meter: np.ndarray) -> dict:
    """Leave-one-out error is reported because the fit always looks good on its own points."""
    if len(sensor) < 3 or np.ptp(sensor) == 0:
        raise ValueError("at least three different points are needed")
    gain, offset = np.polyfit(sensor, reference, 1)
    keep = ~np.eye(len(sensor), dtype=bool)
    if min(np.ptp(sensor[k]) for k in keep) == 0:
        raise ValueError("at least three different points are needed")
    left_out = np.array([reference[i] - np.polyval(np.polyfit(sensor[k], reference[k], 1), sensor[i])
                         for i, k in enumerate(keep)])  # fmt: skip
    spread = float(np.sqrt(np.mean(left_out**2)))
    return {"points": len(sensor), "gain": float(gain), "offset": float(offset),
            "error_before": float(np.abs(reference - sensor).max()),
            "error_left_out": float(np.abs(left_out).max()),
            "standard_uncertainty": float(np.hypot(spread, meter.max())),
            "from": float(sensor.min()), "to": float(sensor.max())}  # fmt: skip


def report(path: Path) -> str:
    with path.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    try:
        points = [(r["quantity"], float(r["reference"]), float(r["sensor"]),
                   float(r["reference_uncertainty"])) for r in rows]  # fmt: skip
    except (KeyError, TypeError, ValueError) as e:
        raise ValueError(f"every row needs the four columns with numbers ({e})") from None
    if not points or {p[0] for p in points} - FIRMWARE.keys():
        raise ValueError("quantity must be voltage_mv or current_ma")
    if not np.isfinite([p[1:] for p in points]).all():
        raise ValueError("every value must be a finite number")
    out = []
    for quantity, (gain, offset) in FIRMWARE.items():
        chosen = np.array([p[1:] for p in points if p[0] == quantity])
        if not len(chosen):
            continue
        r = fit(*chosen.T)
        out += [f"{quantity}: {r['points']} points, valid from {r['from']:g} to {r['to']:g}",
                f"  const float {gain} = {r['gain']:.6f}, {offset} = {r['offset']:.4f};",
                f"  largest error before: {r['error_before']:.3f}",
                f"  largest error on a point left out of the fit: {r['error_left_out']:.3f}",
                f"  standard uncertainty after calibration: {r['standard_uncertainty']:.3f}"
                f" (k = 2: {2 * r['standard_uncertainty']:.3f})"]  # fmt: skip
    return "\n".join(out)
