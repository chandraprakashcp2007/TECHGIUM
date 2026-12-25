"""Fit one fold and assess recordings with it. Used by experiments, dashboard and live replay."""

from __future__ import annotations

import random
from dataclasses import asdict, dataclass

import numpy as np

from healthhalo.gate import Decision, GateConfig, Verdict, decide
from healthhalo.isu import C2_CURRENT_A, RATED_AH, Record, cell_metadata
from healthhalo.models import Linear, group_conformal_quantile
from healthhalo.quality import Finding, Limits, fit_limits, inspect
from healthhalo.splits import SplitManifest, check_split
from healthhalo.telemetry import Telemetry, window_features

FOLD_SEED = 20261225
N_FOLDS = 6
N_CALIBRATION = 10


def folds(records: list[Record]) -> list[SplitManifest]:
    """Rotating train / calibration / test folds. Conditions never cross a split."""
    meta = cell_metadata(records)
    conditions = sorted({m.condition_id for m in meta})
    random.Random(FOLD_SEED).shuffle(conditions)
    size = len(conditions) // N_FOLDS
    out = []
    for f in range(N_FOLDS):
        order = conditions[size * f :] + conditions[: size * f]
        parts = {"test": order[:size], "calibration": order[size : size + N_CALIBRATION],
                 "train": order[size + N_CALIBRATION :]}  # fmt: skip
        manifest = SplitManifest(
            seed=FOLD_SEED,
            splits={
                name: tuple(m.cell_id for m in meta if m.condition_id in part)
                for name, part in parts.items()
            },
        )
        check_split(manifest, meta)
        out.append(manifest)
    return out


def design(records: list[Record]) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Features, labels and cell IDs for clean records that cover the window."""
    rows = [
        (f, r.soh, r.cell_id)
        for r in records
        if not r.quarantine and (f := window_features(r.telemetry, RATED_AH)) is not None
    ]
    x, y, g = zip(*rows, strict=True)
    return np.array(x), np.array(y), np.array(g)


@dataclass(frozen=True)
class Bundle:
    """Everything needed to assess a recording from a cell that took no part in fitting."""

    model: Linear
    quantile: float
    limits: Limits
    test_cells: tuple[str, ...]

    def to_dict(self) -> dict:
        return {"model": self.model.to_dict(), "quantile": self.quantile,
                "limits": asdict(self.limits), "test_cells": self.test_cells}  # fmt: skip

    @classmethod
    def from_dict(cls, d: dict) -> Bundle:
        return cls(Linear.from_dict(d["model"]), d["quantile"], Limits(**d["limits"]),
                   tuple(d["test_cells"]))  # fmt: skip


def split_records(records: list[Record], split: SplitManifest) -> dict[str, list[Record]]:
    return {
        name: [r for r in records if r.cell_id in set(cells)]
        for name, cells in split.splits.items()
    }


def fit(records: list[Record], split: SplitManifest, config: GateConfig) -> Bundle:
    parts = split_records(records, split)
    model = Linear().fit(*design(parts["train"]))
    x, y, g = design(parts["calibration"])
    value, scale = model.predict(x)
    quantile = group_conformal_quantile(np.abs(value - y) / scale, g, config.nominal_coverage)
    limits = fit_limits(
        [r.telemetry for r in parts["train"] if not r.quarantine],
        RATED_AH, C2_CURRENT_A, config.warn_margin,
    )  # fmt: skip
    return Bundle(model, quantile, limits, split.splits["test"])


@dataclass(frozen=True)
class Outcome:
    """Research view: holds the raw prediction even when it is rejected. Never show to a user."""

    value: float | None
    half_width: float | None
    findings: list[Finding]
    verdict: Verdict


def assess(bundle: Bundle, tel: Telemetry, config: GateConfig, in_scope: bool = True) -> Outcome:
    features = window_features(tel, RATED_AH) if in_scope else None
    value = half = None
    if features is not None:
        v, s = bundle.model.predict(features[None])
        value, half = float(v[0]), float(bundle.quantile * s[0])
    findings = inspect(
        tel, features, bundle.limits, rated_ah=RATED_AH, reference_a=C2_CURRENT_A,
        abstain_ratio=config.abstain_ratio, missing_abstain=config.missing_abstain,
        use_reference=config.use_current_reference,
    )  # fmt: skip
    verdict = decide(
        in_scope=in_scope,
        window_covered=features is not None,
        half_width=half if half is not None else float("inf"),
        findings=findings,
        config=config,
    )
    assert verdict.decision is Decision.ABSTAIN or value is not None
    return Outcome(value, half, findings, verdict)
