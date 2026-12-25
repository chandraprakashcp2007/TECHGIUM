"""Small SOH baselines. Each predicts a value and a relative error scale for its interval."""

from __future__ import annotations

from typing import Protocol

import numpy as np
from sklearn.ensemble import GradientBoostingRegressor, RandomForestRegressor


class Model(Protocol):
    name: str

    def fit(self, x: np.ndarray, y: np.ndarray, groups: np.ndarray) -> Model: ...
    def predict(self, x: np.ndarray) -> tuple[np.ndarray, np.ndarray]: ...


def cell_weights(groups: np.ndarray) -> np.ndarray:
    """Every cell counts equally, however many tests it has."""
    _, inverse, counts = np.unique(groups, return_inverse=True, return_counts=True)
    return 1 / (counts[inverse] * len(counts))


class MeanBaseline:
    """Ignores the input. A model must beat this to be worth using."""

    name = "mean"

    def fit(self, x, y, groups):
        self.mean = float(cell_weights(groups) @ y)
        return self

    def predict(self, x):
        return np.full(len(x), self.mean), np.ones(len(x))


class WindowRatio:
    """Physics-informed: SOH is proportional to the charge delivered in the window."""

    name = "window_ratio"

    def fit(self, x, y, groups):
        w, q = cell_weights(groups), x.sum(1)
        self.k = float((w * q) @ y / ((w * q) @ q))
        return self

    def predict(self, x):
        return self.k * x.sum(1), np.ones(len(x))


class Linear:
    """Lightly ridge-regularised linear regression on the three band charges.

    The scale grows with distance from the training data: sqrt(1 + d^2 / cells), where d is the
    Mahalanobis distance. This is a heuristic; the calibration step decides the actual width.
    """

    name = "linear"

    def __init__(self, penalty: float = 1e-3):
        self.penalty = penalty

    def fit(self, x, y, groups):
        w = cell_weights(groups)
        self.center = w @ x
        z = x - self.center
        cov = (z * w[:, None]).T @ z
        self.precision = np.linalg.inv(cov + self.penalty * np.trace(cov) / len(cov) * np.eye(3))
        self.intercept = float(w @ y)
        self.coef = self.precision @ ((z * w[:, None]).T @ (y - self.intercept))
        self.cells = len(np.unique(groups))
        return self

    def predict(self, x):
        z = x - self.center
        distance2 = np.einsum("ij,jk,ik->i", z, self.precision, z)
        return self.intercept + z @ self.coef, np.sqrt(1 + distance2 / self.cells)

    def to_dict(self) -> dict:
        return {"center": self.center.tolist(), "precision": self.precision.tolist(),
                "intercept": self.intercept, "coef": self.coef.tolist(),
                "cells": self.cells}  # fmt: skip

    @classmethod
    def from_dict(cls, d: dict) -> Linear:
        m = cls()
        m.center, m.precision, m.coef = (np.array(d[k]) for k in ("center", "precision", "coef"))
        m.intercept, m.cells = d["intercept"], d["cells"]
        return m


class Forest:
    """Random forest; the spread between trees is the scale."""

    name = "random_forest"

    def __init__(self, seed: int = 0):
        self.model = RandomForestRegressor(200, min_samples_leaf=5, random_state=seed)

    def fit(self, x, y, groups):
        self.model.fit(x, y, sample_weight=cell_weights(groups) * len(y))
        return self

    def predict(self, x):
        trees = np.stack([t.predict(x) for t in self.model.estimators_])
        return trees.mean(0), trees.std(0) + 0.005


class Hybrid:
    """Physics plus learning: the window ratio, corrected by a ridge model of its residual.

    A linear correction to a linear physics term is itself linear, so this can differ from
    `Linear` only through the ridge penalty.
    """

    name = "hybrid"

    def fit(self, x, y, groups):
        self.physics = WindowRatio().fit(x, y, groups)
        self.residual = Linear().fit(x, y - self.physics.predict(x)[0], groups)
        return self

    def predict(self, x):
        correction, scale = self.residual.predict(x)
        return self.physics.predict(x)[0] + correction, scale


class Boosting:
    """Small gradient boosting model. Its interval has constant width."""

    name = "boosting"

    def fit(self, x, y, groups):
        self.model = GradientBoostingRegressor(
            n_estimators=100, max_depth=2, learning_rate=0.05, min_samples_leaf=5, random_state=0
        ).fit(x, y, sample_weight=cell_weights(groups) * len(y))
        return self

    def predict(self, x):
        return self.model.predict(x), np.ones(len(x))


def group_conformal_quantile(scores: np.ndarray, groups: np.ndarray, coverage: float) -> float:
    """Hierarchical split-conformal quantile: each calibration cell carries weight 1/(K+1).

    Valid on average for a new record from a new cell if cells are exchangeable. It says nothing
    about corrupted input. Returns infinity when there are too few cells for the coverage asked.
    """
    order = np.argsort(scores)
    k = len(np.unique(groups))
    mass = np.cumsum(cell_weights(groups)[order]) * k / (k + 1)
    index = int(np.searchsorted(mass, coverage - 1e-12))
    return float(scores[order][index]) if index < len(scores) else float("inf")
