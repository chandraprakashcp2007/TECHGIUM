"""E02: SOH baselines on clean, held-out cells. Also saves the fitted folds for the dashboard.

Run: uv run python experiments/E02_baselines/run.py --out artifacts/E02
"""

import argparse
import json
from pathlib import Path

import numpy as np

from healthhalo import isu, pipeline
from healthhalo.gate import GateConfig
from healthhalo.manifest import write_manifest
from healthhalo.models import (
    Forest,
    Linear,
    MeanBaseline,
    WindowRatio,
    cell_weights,
    group_conformal_quantile,
)

BANDS = {"SOH >= 0.8": (0.8, 2.0), "0.6 <= SOH < 0.8": (0.6, 0.8), "SOH < 0.6": (0.0, 0.6)}


def bootstrap(per_cell: np.ndarray, seed: int = 0) -> list[float]:
    rng = np.random.default_rng(seed)
    draws = rng.integers(0, len(per_cell), (4000, len(per_cell)))
    return np.percentile(per_cell[draws].mean(1), [2.5, 97.5]).tolist()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    out = parser.parse_args().out
    out.mkdir(parents=True, exist_ok=False)
    config = GateConfig()
    records = isu.load()
    splits = pipeline.folds(records)
    x, y, g = pipeline.design(records)
    cells = np.unique(g)
    results = {}
    for factory in (MeanBaseline, WindowRatio, Linear, Forest):
        value, half = np.zeros(len(y)), np.zeros(len(y))
        for s in splits:
            train, cal, test = (np.isin(g, s.splits[k]) for k in ("train", "calibration", "test"))
            model = factory().fit(x[train], y[train], g[train])
            v, scale = model.predict(x[cal])
            q = group_conformal_quantile(np.abs(v - y[cal]) / scale, g[cal], 0.9)
            value[test], scale = model.predict(x[test])
            half[test] = q * scale
        error, w = np.abs(value - y), cell_weights(g)
        covered = error <= half
        mae_cell = np.array([error[g == c].mean() for c in cells])
        cov_cell = np.array([covered[g == c].mean() for c in cells])
        results[factory.name] = {
            "mae": float(w @ error),
            "mae_ci95": bootstrap(mae_cell),
            "rmse": float(np.sqrt(w @ error**2)),
            "coverage": float(w @ covered),
            "coverage_ci95": bootstrap(cov_cell),
            "worst_cell_coverage": float(cov_cell.min()),
            "median_half_width": float(np.median(half)),
            "share_error_above_0.10": float(w @ (error > 0.10)),
            "mae_by_band": {
                k: {
                    "mae": float(error[(y >= a) & (y < b)].mean()),
                    "records": int(((y >= a) & (y < b)).sum()),
                }
                for k, (a, b) in BANDS.items()
            },  # fmt: skip
        }
        if factory is Linear:
            points = [
                {"cell": c, "truth": round(float(a), 4), "value": round(float(b), 4),
                 "half": round(float(h), 4)}
                for c, a, b, h in zip(g, y, value, half, strict=True)
            ]  # fmt: skip
    results = {"records": len(y), "cells": len(cells), "models": results, "linear_points": points}
    bundles = [pipeline.fit(records, s, config).to_dict() for s in splits]
    for name, body in (("metrics", results), ("bundles", bundles),
                       ("splits", [s.model_dump() for s in splits])):  # fmt: skip
        (out / f"{name}.json").write_text(json.dumps(body), encoding="utf-8", newline="\n")
    path = write_manifest(
        out, experiment_id="E02", seed=pipeline.FOLD_SEED, config=config.model_dump(),
        is_synthetic=False, inputs=[isu.PROCESSED / "records.csv", isu.PROCESSED / "telemetry.npz"],
        limitations=[
            "24 cells, one per condition, one dataset, NMC/graphite laboratory cells.",
            "The voltage window was chosen after viewing its correlation with SOH on all cells.",
        ],
    )  # fmt: skip
    results.pop("linear_points")
    print(json.dumps(results, indent=1))
    print(json.loads(path.read_text(encoding="utf-8"))["run_id"])


if __name__ == "__main__":
    main()
