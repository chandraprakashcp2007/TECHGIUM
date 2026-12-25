"""Two additions to the gate: a learned risk score, and a check against the cell's own history."""

from __future__ import annotations

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from healthhalo.quality import CHECKS, Limits, shape_distance, statistics
from healthhalo.telemetry import Telemetry

BASE = tuple(k for k, c in CHECKS.items() if not c.needs_reference)
HISTORY = 3


def evidence(tel: Telemetry, features, half_width, limits: Limits, rated_ah, reference_a):
    """Log size of each check relative to its limit, then the interval half-width."""
    stats = statistics(tel, rated_ah, reference_a) | {"shape": shape_distance(features, limits)}
    out = []
    for name in BASE:
        limit = limits.warn[name] or 0.2  # "missing" has a zero limit; 0.2 is the abstain level
        ratio = stats[name] / limit
        out.append(np.log1p(min(ratio, 1e3)) if np.isfinite(ratio) else 0.0)
    return np.array([*out, half_width if half_width is not None else np.nan])


class RiskScore:
    """Probability that an estimate is off by more than the tolerance, learned from faults."""

    def fit(self, x: np.ndarray, bad: np.ndarray, weight: np.ndarray) -> RiskScore:
        self.model = make_pipeline(StandardScaler(), LogisticRegression(max_iter=500))
        self.model.fit(x, bad, logisticregression__sample_weight=weight)
        return self

    def predict(self, x: np.ndarray) -> np.ndarray:
        return self.model.predict_proba(x)[:, 1]


def history_deviation(days: np.ndarray, estimates: np.ndarray, day: float, value: float) -> float:
    """Distance of an estimate from a line through the cell's last three estimates."""
    if len(days) < HISTORY:
        return float("nan")
    x, y = np.asarray(days[-HISTORY:], float), np.asarray(estimates[-HISTORY:], float)
    slope, base = np.polyfit(x - x[-1], y, 1)
    return float(abs(value - (base + slope * (day - x[-1]))))
