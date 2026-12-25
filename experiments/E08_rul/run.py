"""E08: remaining useful life under continued laboratory cycling.

Protocol: docs/decisions/0003-step3-protocol.md
Run: uv run python experiments/E08_rul/run.py --out artifacts/E08
"""

import argparse
import json
from collections import defaultdict
from pathlib import Path

import numpy as np

from healthhalo import isu, pipeline, rul
from healthhalo.gate import GateConfig
from healthhalo.manifest import write_manifest
from healthhalo.models import cell_weights, group_conformal_quantile

CONFIG = GateConfig()


def rows_for(bundle, cells: dict, names) -> list[dict]:
    """One row per test with enough history, before the cell reaches end of life."""
    out = []
    for cell in names:
        records = cells[cell]
        end = rul.end_of_life_day([r.days for r in records], np.array([r.soh for r in records]))
        days, est = [], []
        for r in records:
            o = pipeline.assess(bundle, r.telemetry, CONFIG)
            if o.verdict.decision == "ABSTAIN":
                continue
            days.append(r.days)
            est.append(o.value)
            f = rul.history_features(np.array(days), np.array(est))
            if f is None or est[-1] <= rul.END_OF_LIFE or (end is not None and r.days >= end):
                continue
            out.append({"cell": cell, "rpt": r.rpt, "x": f, "end": end, "days": r.days,
                        "y": None if end is None else end - r.days})  # fmt: skip
    return out


def arrays(rows):
    rows = [r for r in rows if r["y"] is not None]
    return (np.array([r["x"] for r in rows]), np.array([r["y"] for r in rows]),
            np.array([r["cell"] for r in rows]))  # fmt: skip


def interval(x):
    draws = np.random.default_rng(0).integers(0, len(x), (4000, len(x)))
    lo, hi = np.percentile(np.asarray(x)[draws].mean(1), [2.5, 97.5])
    return {"value": float(np.mean(x)), "ci95": [float(lo), float(hi)]}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    out = parser.parse_args().out
    out.mkdir(parents=True, exist_ok=False)
    records = isu.load()
    cells = defaultdict(list)
    for r in records:
        cells[r.cell_id].append(r)
    for v in cells.values():
        v.sort(key=lambda r: r.days)
    censored = [
        c
        for c, v in cells.items()
        if rul.end_of_life_day([r.days for r in v], np.array([r.soh for r in v])) is None
    ]

    points, models = [], []
    for split in pipeline.folds(records):
        bundle = pipeline.fit(records, split, CONFIG)
        parts = {k: rows_for(bundle, cells, v) for k, v in split.splits.items()}
        train, cal = arrays(parts["train"]), arrays(parts["calibration"])
        model = rul.RulModel.fit(train, cal, CONFIG.nominal_coverage)
        models.append(model.to_dict() | {"test_cells": split.splits["test"]})
        life = float(cell_weights(train[2]) @ (train[1] + train[0][:, 2]))
        cap = float((train[1] + train[0][:, 2]).max())
        methods = {
            "ridge": model.predict,
            "mean_life": lambda x, life=life: np.maximum(0, life - x[:, 2]),
            "trend": lambda x, cap=cap: rul.trend(x, cap),
        }
        half = {k: group_conformal_quantile(np.abs(f(cal[0]) - cal[1]), cal[2],
                                            CONFIG.nominal_coverage)
                for k, f in methods.items()}  # fmt: skip
        for r in parts["test"]:
            p = {"cell": r["cell"], "rpt": r["rpt"], "truth": r["y"],
                 "calibration_cells": len(set(cal[2]))}  # fmt: skip
            for k, f in methods.items():
                p[k] = float(f(r["x"][None])[0])
                p[k + "_half"] = half[k] if np.isfinite(half[k]) else None
            points.append(p)

    scored = [p for p in points if p["truth"] is not None]
    result = {"cells": len(cells), "censored_cells": sorted(censored), "tests_scored": len(scored),
              "cells_scored": len({p["cell"] for p in scored}), "methods": {}}  # fmt: skip
    for k in ("ridge", "mean_life", "trend"):
        error, inside, width = defaultdict(list), defaultdict(list), []
        for p in scored:
            e = abs(p[k] - p["truth"])
            error[p["cell"]].append(e)
            if p[k + "_half"] is not None:
                inside[p["cell"]].append(e <= p[k + "_half"])
                width.append(p[k + "_half"])
        result["methods"][k] = {
            "mae_days": interval([np.mean(v) for v in error.values()]),
            "coverage": interval([np.mean(v) for v in inside.values()]) if inside else None,
            "median_half_width_days": float(np.median(width)) if width else None,
            "tests_with_interval": len(width),
        }
    result["answered_by_gate"] = float(np.mean([
        p["ridge_half"] is not None and p["ridge_half"] <= rul.MAX_HALF_WIDTH_DAYS
        for p in points]))  # fmt: skip
    result["points"] = scored
    (out / "metrics.json").write_text(json.dumps(result, allow_nan=False), encoding="utf-8")
    for m in models:  # JSON has no infinity; a missing quantile means "withhold"
        m["quantile"] = m["quantile"] if np.isfinite(m["quantile"]) else None
    (out / "models.json").write_text(json.dumps(models, allow_nan=False), encoding="utf-8")
    write_manifest(
        out, experiment_id="E08", seed=pipeline.FOLD_SEED, config=CONFIG.model_dump(),
        is_synthetic=False,
        inputs=[isu.PROCESSED / "records.csv", isu.PROCESSED / "telemetry.npz"],
        limitations=[
            "Days of the same constant laboratory cycling, not vehicle life.",
            "Cells that never reached 80% are excluded, which biases results toward short lives.",
            "Training-cell histories use in-sample SOH estimates.",
        ],
    )  # fmt: skip
    print(json.dumps({k: v for k, v in result.items() if k != "points"}, indent=1))


if __name__ == "__main__":
    main()
