"""Sensor-quality checks. A finding is evidence of unusual data, never proof of tampering."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

import numpy as np

from healthhalo.telemetry import Telemetry, window_features

WARMUP_S = 60.0


@dataclass(frozen=True)
class Check:
    label: str
    unit: str
    explains: str
    needs_reference: bool = False


CHECKS = {
    "missing": Check("Missing values", "share", "Samples have no reading."),
    "gap": Check("Data gap", "s", "The longest pause between samples is unusual."),
    "interval": Check("Sampling interval", "s", "Samples arrive less often than expected."),
    "timestamps": Check("Timestamp order", "share", "Timestamps repeat or run backwards."),
    "stuck": Check("Stuck voltage", "s", "Voltage repeats exactly for too long."),
    "jump_v": Check("Voltage jump", "V", "Voltage changes too much between two samples."),
    "noise_v": Check("Voltage noise", "V", "Voltage scatter is above normal."),
    "jump_i": Check("Current jump", "A", "Current changes too much between two samples."),
    "noise_i": Check("Current noise", "A", "Current scatter is above normal."),
    "shape": Check("Voltage-charge consistency", "distance",
                   "Charge per voltage band does not match clean discharges."),
    "level_i": Check("Current against programme", "ratio",
                     "Measured current differs from the programmed current.", True),
    "drift_i": Check("Current drift", "ratio",
                     "Current drifts during a constant-current test.", True),
}  # fmt: skip


@dataclass(frozen=True)
class Finding:
    check: str
    statistic: float
    limit: float
    severity: str  # WARNING or ABSTAIN
    detected_at_s: float


def _noise(x: np.ndarray) -> float:
    d = np.diff(x, 2)
    return float(1.4826 * np.median(np.abs(d - np.median(d))) / np.sqrt(6)) if len(d) > 5 else 0.0


def _first(t: np.ndarray, mask: np.ndarray) -> float:
    return float(t[np.argmax(mask)]) if mask.any() else float(t[-1])


def statistics(tel: Telemetry, rated_ah: float, reference_a: float) -> dict[str, float]:
    """One number per check; larger is more suspicious. NaN when a check cannot run."""
    ok = np.isfinite(tel.v) & np.isfinite(tel.i)
    settled = ok & (tel.t >= WARMUP_S)
    t, v, i = tel.t[settled], tel.v[settled], tel.i[settled]
    out = dict.fromkeys(CHECKS, float("nan"))
    if len(tel.t) < 3 or len(t) < 10:
        return out
    dt = np.diff(tel.t)
    changes = np.flatnonzero(np.diff(v) != 0)
    bounds = np.concatenate([[0], changes + 1, [len(v)]])
    out |= {
        "missing": float(1 - ok.mean()),
        "gap": float(dt.max()),
        "interval": float(np.median(dt)),
        "timestamps": float((dt <= 0).mean()),
        "stuck": float(np.max(t[bounds[1:] - 1] - t[bounds[:-1]])),
        "jump_v": float(np.abs(np.diff(v)).max()),
        "noise_v": _noise(v),
        "jump_i": float(np.abs(np.diff(i)).max()),
        "noise_i": _noise(i),
        "level_i": float(abs(np.median(i) / reference_a - 1)),
        "drift_i": float(abs(np.polyfit(t - t[0], i, 1)[0] * (t[-1] - t[0]) / reference_a)),
    }
    return out


@dataclass(frozen=True)
class Limits:
    """Warning limits learned from clean training cells."""

    warn: dict[str, float]
    shape_center: tuple[float, ...]
    shape_precision: tuple[tuple[float, ...], ...]


def _shape(features: np.ndarray) -> np.ndarray:
    share = np.maximum(features, 1e-9) / np.maximum(features.sum(), 1e-9)
    return np.log(share[:2] / share[2])


def shape_distance(features: np.ndarray | None, limits: Limits) -> float:
    if features is None:
        return float("nan")
    z = _shape(features) - np.array(limits.shape_center)
    return float(np.sqrt(z @ np.array(limits.shape_precision) @ z))


def fit_limits(
    clean: Iterable[Telemetry], rated_ah: float, reference_a: float, margin: float
) -> Limits:
    clean = list(clean)
    stats = [statistics(t, rated_ah, reference_a) for t in clean]
    shapes = np.array([_shape(f) for t in clean if (f := window_features(t, rated_ah)) is not None])
    center = shapes.mean(0)
    precision = np.linalg.inv(np.cov(shapes.T) + 1e-6 * np.eye(2))
    z = shapes - center
    warn = {k: margin * float(np.nanmax([s[k] for s in stats])) for k in CHECKS if k != "shape"}
    warn["missing"] = 0.0
    warn["shape"] = margin * float(np.sqrt(np.einsum("ij,jk,ik->i", z, precision, z)).max())
    return Limits(warn, tuple(center.tolist()), tuple(map(tuple, precision.tolist())))


def inspect(
    tel: Telemetry,
    features: np.ndarray | None,
    limits: Limits,
    *,
    rated_ah: float,
    reference_a: float,
    abstain_ratio: float,
    missing_abstain: float,
    use_reference: bool,
) -> list[Finding]:
    stats = statistics(tel, rated_ah, reference_a)
    stats["shape"] = shape_distance(features, limits)
    findings = []
    for name, value in stats.items():
        limit = limits.warn[name]
        if (CHECKS[name].needs_reference and not use_reference) or not value > limit:
            continue
        stop = missing_abstain if name == "missing" else abstain_ratio * limit
        severity = "ABSTAIN" if value >= stop else "WARNING"
        findings.append(Finding(name, value, limit, severity, _when(tel, name, limit)))
    return findings


def _when(tel: Telemetry, name: str, limit: float) -> float:
    """Earliest time the check could have fired. Whole-window checks fire at the end."""
    t, v, i = tel.t, tel.v, tel.i
    dt = np.diff(t)
    if name == "missing":
        return _first(t, ~(np.isfinite(v) & np.isfinite(i)))
    if name == "gap":
        return _first(t[1:], dt > limit)
    if name == "timestamps":
        return _first(t[1:], dt <= 0)
    if name in ("jump_v", "jump_i"):
        ok = np.isfinite(v) & np.isfinite(i) & (t >= WARMUP_S)
        x = (v if name == "jump_v" else i)[ok]
        return _first(t[ok][1:], np.abs(np.diff(x)) > limit)
    if name == "stuck":
        ok = np.isfinite(v) & (t >= WARMUP_S)
        start = t[ok][0]
        for k in range(1, ok.sum()):
            if v[ok][k] != v[ok][k - 1]:
                start = t[ok][k]
            elif t[ok][k] - start > limit:
                return float(t[ok][k])
    return float(np.nanmax(t))
