"""One discharge recording, and the partial-window features taken from it."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

# Input window on the C/2 discharge. The label is the separate C/5 discharge capacity.
WINDOW_V = (4.0, 3.6)
EDGES_V = np.linspace(*WINDOW_V, 4)
FEATURES = ("q_4.00_3.87", "q_3.87_3.73", "q_3.73_3.60")


@dataclass(frozen=True)
class Telemetry:
    """Time (s), voltage (V) and current (A, negative on discharge). NaN means missing."""

    t: np.ndarray
    v: np.ndarray
    i: np.ndarray

    def __post_init__(self) -> None:
        if not len(self.t) == len(self.v) == len(self.i):
            raise ValueError("t, v and i must have equal length")


def window_features(tel: Telemetry, rated_ah: float) -> np.ndarray | None:
    """Charge delivered in three voltage bands, as a fraction of rated capacity.

    Returns None when the recording does not cover the whole window. Nothing after the first
    sample at or below the lower edge is used, so the full discharge never reaches a model.
    """
    ok = np.isfinite(tel.t) & np.isfinite(tel.v) & np.isfinite(tel.i)
    t, v, i = tel.t[ok], tel.v[ok], tel.i[ok]
    if len(t) < 10:
        return None
    charge = np.concatenate([[0.0], np.cumsum(-(i[1:] + i[:-1]) / 2 * np.diff(t))]) / 3600
    at_edge = []
    for edge in EDGES_V:
        k = int(np.argmax(v <= edge))
        if k == 0:  # already below the edge at the start, or never reaches it
            return None
        w = (v[k - 1] - edge) / (v[k - 1] - v[k])
        at_edge.append(charge[k - 1] + w * (charge[k] - charge[k - 1]))
    return np.diff(at_edge) / rated_ah
