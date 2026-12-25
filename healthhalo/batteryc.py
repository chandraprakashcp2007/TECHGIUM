"""Battery-C pilot: simulated telemetry faults in physical units.

Inputs only; labels are never touched. These are simulations, not recordings of failed sensors.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

import numpy as np

from healthhalo.telemetry import Telemetry

VERSION = "pilot-0.1"
ONE_C_AMPS = 0.25
WARMUP_S = 60.0  # localised faults start after the initial transient


@dataclass(frozen=True)
class Family:
    id: str
    name: str
    channel: str
    unit: str
    levels: tuple[float, float, float, float, float]
    sourced_levels: tuple[int, ...] = ()  # 1-based levels tied to a sensor document
    source: str = ""


_ACCURACY = "TI BQ79616-Q1 datasheet, headline ADC accuracy"
_HALL = "TI TMCS1108-Q1 datasheet, typical and maximum total error"
FAMILIES = {
    f.id: f
    for f in (
        Family("F01", "Random dropout", "V and I", "share of samples", (0.05, 0.1, 0.2, 0.4, 0.6)),
        Family("F02", "Burst dropout", "all", "s", (60, 180, 300, 600, 900)),
        Family("F03", "Stuck voltage", "V", "s", (60, 180, 300, 600, 900)),
        Family("F04V", "Voltage bias", "V", "mV", (1.5, 5, 10, 20, 50), (1,), _ACCURACY),
        Family("F04I", "Current bias", "I", "% of 1C", (0.5, 1, 2, 5, 10)),
        Family("F05I", "Current gain error", "I", "%", (1, 3, 5, 10, 20), (1, 2), _HALL),
        Family("F06V", "Linear voltage drift", "V", "mV at end", (5, 10, 20, 50, 100)),
        Family("F06I", "Linear current drift", "I", "% at end", (1, 3, 5, 10, 20)),
        Family("F07I", "Quadratic current drift", "I", "% at end", (1, 3, 5, 10, 20)),
        Family("F08V", "Voltage noise", "V", "mV sd", (1, 3, 5, 10, 20)),
        Family("F08I", "Current noise", "I", "% of 1C sd", (1, 2, 5, 10, 20)),
        Family("F09V", "Voltage spikes", "V", "mV", (10, 20, 50, 100, 200)),
        Family("F10V", "Voltage resolution loss", "V", "mV step", (1, 5, 10, 20, 50)),
        Family("F11V", "Voltage clipping", "V", "V ceiling", (4.15, 4.1, 4.05, 3.95, 3.8)),
        Family("F12V", "Voltage delay", "V", "s", (5, 30, 60, 120, 300)),
        Family("F13", "Downsampling", "all", "s interval", (10, 30, 60, 120, 300)),
        Family("F14", "Timestamp errors", "time", "share of samples", (0.02, 0.05, 0.1, 0.2, 0.4)),
        Family("F15V", "Sudden voltage offset", "V", "mV", (5, 10, 20, 50, 100)),
        Family("F15I", "Sudden current offset", "I", "% of 1C", (1, 3, 5, 10, 20)),
    )
}


@dataclass(frozen=True)
class Corrupted:
    telemetry: Telemetry
    onset_s: float


def corrupt(tel: Telemetry, family: str, level: int, rng: np.random.Generator) -> Corrupted:
    """Apply one fault. Level 0 returns the input unchanged; levels run 1 to 5."""
    spec = FAMILIES[family]
    if level == 0:
        return Corrupted(tel, 0.0)
    if not 1 <= level <= 5:
        raise ValueError("level must be 0 to 5")
    size = spec.levels[level - 1]
    t, v, i = tel.t.copy(), tel.v.copy(), tel.i.copy()
    span = max(t[-1] - WARMUP_S, 1.0)
    onset = WARMUP_S + float(rng.uniform(0.1, 0.6)) * span
    sign = 1.0 if rng.random() < 0.5 else -1.0
    ramp = np.clip((t - WARMUP_S) / span, 0, 1)
    from_start = 0.0
    n = len(t)

    match family:
        case "F01":
            lost = rng.random(n) < size
            v[lost], i[lost] = np.nan, np.nan
            onset = float(t[np.argmax(lost)]) if lost.any() else from_start
        case "F02":
            keep = (t < onset) | (t >= onset + size)
            t, v, i = t[keep], v[keep], i[keep]
        case "F03":
            held = (t >= onset) & (t < onset + size)
            v[held] = v[np.argmax(t >= onset)]
        case "F04V":
            v, onset = v + sign * size / 1000, from_start
        case "F04I":
            i, onset = i + sign * size / 100 * ONE_C_AMPS, from_start
        case "F05I":
            i, onset = i * (1 + sign * size / 100), from_start
        case "F06V":
            v, onset = v + sign * size / 1000 * ramp, WARMUP_S
        case "F06I":
            i, onset = i * (1 + sign * size / 100 * ramp), WARMUP_S
        case "F07I":
            i, onset = i * (1 + sign * size / 100 * ramp**2), WARMUP_S
        case "F08V":
            v, onset = v + rng.normal(0, size / 1000, n), from_start
        case "F08I":
            i, onset = i + rng.normal(0, size / 100 * ONE_C_AMPS, n), from_start
        case "F09V":
            hit = (rng.random(n) < 0.01) & (t >= WARMUP_S)
            hit[np.argmax(t >= onset)] = True
            v[hit] += rng.choice([-1, 1], hit.sum()) * size / 1000
            onset = float(t[np.argmax(hit)])
        case "F10V":
            v, onset = np.round(v / (size / 1000)) * size / 1000, from_start
        case "F11V":
            v, onset = np.minimum(v, size), from_start
        case "F12V":
            v, onset = np.interp(t - size, t, v), from_start
        case "F13":
            keep = np.zeros(n, bool)
            due = -np.inf
            for k in range(n):
                if t[k] >= due:
                    keep[k], due = True, t[k] + size
            t, v, i, onset = t[keep], v[keep], i[keep], from_start
        case "F14":
            bad = np.flatnonzero(rng.random(n - 1) < size) + 1
            if not bad.size:
                bad = np.array([n // 2])
            onset = float(t[bad[0]])
            t[bad] = t[bad - 1] - rng.uniform(0, 5, bad.size)
        case "F15V":
            v = v + sign * size / 1000 * (t >= onset)
        case "F15I":
            i = i + sign * size / 100 * ONE_C_AMPS * (t >= onset)
    return Corrupted(replace(tel, t=t, v=v, i=i), onset)
