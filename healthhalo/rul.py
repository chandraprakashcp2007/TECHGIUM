"""Remaining useful life under continued laboratory cycling. Definition: decision 0003."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from healthhalo.models import cell_weights, group_conformal_quantile

END_OF_LIFE = 0.80
MIN_HISTORY = 3
TREND_POINTS = 5
MAX_HALF_WIDTH_DAYS = 60.0
FEATURES = ("soh", "slope_per_day", "age_days")


def end_of_life_day(days: np.ndarray, soh: np.ndarray) -> float | None:
    """First crossing of 80% of rated capacity, interpolated. None when never reached."""
    below = np.flatnonzero(np.asarray(soh) <= END_OF_LIFE)
    if not below.size:
        return None
    k = int(below[0])
    if k == 0:
        return float(days[0])
    w = (soh[k - 1] - END_OF_LIFE) / (soh[k - 1] - soh[k])
    return float(days[k - 1] + w * (days[k] - days[k - 1]))


def history_features(days: np.ndarray, estimates: np.ndarray) -> np.ndarray | None:
    """[level, slope, age] from a line through the last five estimates."""
    if len(days) < MIN_HISTORY:
        return None
    x = np.asarray(days[-TREND_POINTS:], float)
    y = np.asarray(estimates[-TREND_POINTS:], float)
    slope, level = np.polyfit(x - x[-1], y, 1)
    return np.array([level, slope, days[-1]])


def trend(features: np.ndarray, cap: float) -> np.ndarray:
    """Days until the fitted line reaches end of life. Capped, because a flat line never does."""
    level, slope = features[:, 0], features[:, 1]
    with np.errstate(divide="ignore", invalid="ignore"):
        days = np.where(slope < 0, (END_OF_LIFE - level) / slope, np.inf)
    return np.clip(days, 0, cap)


@dataclass(frozen=True)
class RulModel:
    center: np.ndarray
    scale: np.ndarray
    coef: np.ndarray
    intercept: float
    quantile: float

    @classmethod
    def fit(cls, train, calibration, coverage: float) -> RulModel:
        """Each argument is (features, days to end of life, cell IDs)."""
        x, y, g = train
        w = cell_weights(g)
        center = w @ x
        scale = np.sqrt(w @ (x - center) ** 2) + 1e-12
        z = (x - center) / scale
        intercept = float(w @ y)
        gram = (z * w[:, None]).T @ z + 1e-2 * np.eye(x.shape[1])
        coef = np.linalg.solve(gram, (z * w[:, None]).T @ (y - intercept))
        m = cls(center, scale, coef, intercept, 0.0)
        xc, yc, gc = calibration
        q = group_conformal_quantile(np.abs(m.predict(xc) - yc), gc, coverage)
        return cls(center, scale, coef, intercept, q)

    def predict(self, x: np.ndarray) -> np.ndarray:
        return np.maximum(0, self.intercept + (x - self.center) / self.scale @ self.coef)

    def to_dict(self) -> dict:
        return {k: v.tolist() if isinstance(v, np.ndarray) else v for k, v in vars(self).items()}

    @classmethod
    def from_dict(cls, d: dict) -> RulModel:
        arrays = {k: np.array(d[k]) for k in ("center", "scale", "coef")}
        return cls(**arrays, intercept=d["intercept"], quantile=d["quantile"])


@dataclass(frozen=True)
class RulVerdict:
    value: float | None
    half_width: float | None
    reason: str  # why there is no number; empty when there is one


def assess(model: RulModel, days, estimates, soh_accepted: bool) -> RulVerdict:
    """RUL for the latest test, or the reason for withholding it."""
    if not soh_accepted:
        return RulVerdict(None, None, "The state-of-health estimate was withheld.")
    if len(days) < MIN_HISTORY:
        return RulVerdict(None, None, "Fewer than three accepted earlier estimates.")
    if estimates[-1] <= END_OF_LIFE:
        return RulVerdict(None, None, "The cell is already below 80% of rated capacity.")
    if not model.quantile <= MAX_HALF_WIDTH_DAYS:
        return RulVerdict(None, None, "The interval is wider than 60 days on either side.")
    features = history_features(days, estimates)
    if features is None:
        return RulVerdict(None, None, "Fewer than three accepted earlier estimates.")
    value = float(model.predict(features[None])[0])
    return RulVerdict(value, model.quantile, "")
