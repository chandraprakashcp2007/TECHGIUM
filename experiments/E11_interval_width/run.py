"""E11: does each model's interval widen on input unlike its training data?

Added after protocol 0003, to test a claim used when choosing the gate's model. Exploratory.
Run: uv run python experiments/E11_interval_width/run.py --out artifacts/E11
"""

import argparse
import json
from pathlib import Path

import numpy as np

from healthhalo import isu, zhu
from healthhalo.gate import GateConfig
from healthhalo.manifest import write_manifest
from healthhalo.models import Boosting, Forest, Linear, group_conformal_quantile
from healthhalo.pipeline import design, folds, split_records
from healthhalo.telemetry import window_features


def summary(value, half, truth, limit):
    error = np.abs(value - truth)
    return {
        "mae": float(error.mean()), "coverage": float((error <= half).mean()),
        "median_half_width": float(np.median(half)), "within_width_limit": float((half <= limit).mean()),
        "wrong_and_within_limit": float(((error > half) & (half <= limit)).mean()),
    }  # fmt: skip


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    config, records = GateConfig(), isu.load()
    outside = {}
    for path in sorted(zhu.RAW.glob("*.csv")):
        runs = zhu.discharges(path)
        outside[path.name] = (np.array([window_features(t, zhu.RATED_AH) for _, _, t in runs]),
                              np.array([c / zhu.RATED_AH for _, c, _ in runs]))  # fmt: skip
    collected = {}
    for split in folds(records):
        parts = split_records(records, split)
        cx, cy, cg = design(parts["calibration"])
        for model in (Linear(), Boosting(), Forest()):
            model.fit(*design(parts["train"]))
            v, s = model.predict(cx)
            q = group_conformal_quantile(np.abs(v - cy) / s, cg, config.nominal_coverage)
            tx, ty, _ = design(parts["test"])
            for name, (x, y) in ({"held-out ISU cells": (tx, ty)} | outside).items():
                v, s = model.predict(x)
                collected.setdefault((model.name, name), []).append((v, q * s, y))
    out = {}
    for (model, data), parts in collected.items():
        v, h, y = (np.concatenate(p) for p in zip(*parts, strict=True))
        out.setdefault(model, {})[data] = summary(v, h, y, config.max_half_width)
    (args.out / "metrics.json").write_text(json.dumps(out, allow_nan=False), encoding="utf-8")
    write_manifest(
        args.out, experiment_id="E11", seed=0, config=config.model_dump(), is_synthetic=False,
        inputs=sorted(zhu.RAW.glob("*.csv")),
        limitations=["Two external cells.", "Chosen after the protocol was written."],
    )  # fmt: skip
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
