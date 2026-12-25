"""E07: extra SOH models, a learned risk gate, and a check against each cell's history.

Protocol: docs/decisions/0003-step3-protocol.md
Run: uv run python experiments/E07_gate/run.py --out artifacts/E07
"""

import argparse
import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

from healthhalo import batteryc, isu, pipeline
from healthhalo.gate import GateConfig
from healthhalo.manifest import write_manifest
from healthhalo.models import (
    Boosting,
    Forest,
    Hybrid,
    Linear,
    cell_weights,
    group_conformal_quantile,
)
from healthhalo.quality import CHECKS
from healthhalo.risk import RiskScore, evidence, history_deviation
from healthhalo.telemetry import window_features

FAMILY_IDS = list(batteryc.FAMILIES)
GROUPS = sorted({f[:3] for f in FAMILY_IDS})
CONFIG = GateConfig()
LARGE = 0.10
CALIBRATION_SEED = 100


def score_records(bundle, records, seeds, clean=True):
    """Evidence, estimate and step 2 decision for clean and corrupted copies of each record."""
    rows, x = [], []
    variants = [("clean", 0, 0)] if clean else []
    variants += [(f, lv, sd) for f in FAMILY_IDS for lv in range(1, 6) for sd in seeds]
    for r in records:
        if r.quarantine:
            continue
        for family, level, seed in variants:
            tel = r.telemetry
            if level:
                key = [seed, FAMILY_IDS.index(family), level, r.rpt, *r.cell_id.encode()]
                tel = batteryc.corrupt(tel, family, level, np.random.default_rng(key)).telemetry
            o = pipeline.assess(bundle, tel, CONFIG)
            features = window_features(tel, isu.RATED_AH)
            x.append(evidence(tel, features, o.half_width, bundle.limits, isu.RATED_AH,
                              isu.C2_CURRENT_A))  # fmt: skip
            rows.append((r.cell_id, r.rpt, r.days, family, level, seed, r.soh,
                         np.nan if o.value is None else o.value,
                         np.nan if o.half_width is None else o.half_width,
                         o.verdict.decision == "NORMAL"))  # fmt: skip
    table = pd.DataFrame(rows, columns=["cell", "rpt", "days", "family", "level", "seed", "truth",
                                        "value", "half", "both"])  # fmt: skip
    return table, np.array(x)


def history(table: pd.DataFrame) -> np.ndarray:
    """Deviation of every row from the line through that cell's earlier clean estimates."""
    clean = table[table["family"] == "clean"].sort_values("days")
    past = {c: (g["days"].to_numpy(), g["value"].to_numpy()) for c, g in clean.groupby("cell")}
    out = np.full(len(table), np.nan)
    for k, (cell, day, value) in enumerate(zip(table["cell"], table["days"], table["value"],
                                               strict=True)):  # fmt: skip
        if np.isfinite(value):
            days, est = past[cell]
            before = (days < day) & np.isfinite(est)
            out[k] = history_deviation(days[before], est[before], day, value)
    return out


def run_fold(index: int):
    records = isu.load()
    split = pipeline.folds(records)[index]
    parts = pipeline.split_records(records, split)
    bundle = pipeline.fit(records, split, CONFIG)

    # extra models on clean data
    train, cal, test = (pipeline.design(parts[k]) for k in ("train", "calibration", "test"))
    clean = {"cell": test[2], "truth": test[1]}
    for model in (Linear(), Hybrid(), Boosting(), Forest()):
        model.fit(*train)
        v, s = model.predict(cal[0])
        q = group_conformal_quantile(np.abs(v - cal[1]) / s, cal[2], CONFIG.nominal_coverage)
        v, s = model.predict(test[0])
        clean[model.name], clean[model.name + "_half"] = v, q * s

    # learned risk gate, trained on corrupted calibration cells
    ct, cx = score_records(bundle, parts["calibration"], (CALIBRATION_SEED,))
    usable = (ct["value"].notna() & np.isfinite(ct["half"])).to_numpy()
    bad = ((ct["value"] - ct["truth"]).abs() > LARGE).to_numpy()
    tt, tx = score_records(bundle, parts["test"], (0, 1, 2))
    ok = (tt["value"].notna() & np.isfinite(tt["half"])).to_numpy()
    risk = np.full(len(tt), np.nan)
    group = ct["family"].str[:3].to_numpy()
    for g in [*GROUPS, "cle"]:
        rows, held = usable & (group != g), ok & (tt["family"].str[:3] == g).to_numpy()
        weight = cell_weights(ct["cell"].to_numpy()[rows]) * rows.sum()
        risk[held] = RiskScore().fit(cx[rows], bad[rows], weight).predict(tx[held])
    tt["risk"] = risk

    # history limit from clean training cells
    lt, _ = score_records(bundle, parts["train"], ())
    limit = float(np.nanquantile(history(lt), 0.99))
    tt["history"] = history(tt)
    tt["history_limit"] = limit
    everything = RiskScore().fit(
        cx[usable], bad[usable], cell_weights(ct["cell"].to_numpy()[usable]) * usable.sum()
    )
    weights = everything.model[-1].coef_[0].tolist()
    return tt, pd.DataFrame(clean), limit, weights


def by_cell(t, values):
    return pd.Series(np.asarray(values, float), index=t.index).groupby(t["cell"]).mean()


def interval(x):
    x = x.dropna().to_numpy()
    draws = np.random.default_rng(0).integers(0, len(x), (4000, len(x)))
    lo, hi = np.percentile(x[draws].mean(1), [2.5, 97.5])
    return {"value": float(x.mean()), "ci95": [float(lo), float(hi)]}


def threshold(t, column, target):
    """Largest limit whose per-cell mean answer rate does not exceed the target."""
    values = np.sort(t[column].dropna().unique())
    lo, hi = 0, len(values) - 1
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if by_cell(t, t[column] <= values[mid]).mean() <= target:
            lo = mid
        else:
            hi = mid - 1
    return float(values[lo])


def compare(t, masks):
    error = (t["value"] - t["truth"]).abs().to_numpy()
    miss = error > t["half"].to_numpy()
    out = {"normal": {}, "silent_large": {}, "silent_miss": {}}
    for name, m in masks.items():
        out["normal"][name] = interval(by_cell(t, m))
        out["silent_large"][name] = interval(by_cell(t, m & (error > LARGE)))
        out["silent_miss"][name] = interval(by_cell(t, m & miss))
    for key, bad in (("silent_large", error > LARGE), ("silent_miss", miss)):
        diff = by_cell(t, bad & masks["risk"]) - by_cell(t, bad & masks["width"])
        out[key]["risk_minus_width"] = interval(diff)
    return out


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    out = parser.parse_args().out
    out.mkdir(parents=True, exist_ok=False)
    with ProcessPoolExecutor(max_workers=6) as pool:
        parts = list(pool.map(run_fold, range(pipeline.N_FOLDS)))
    table = pd.concat([p[0] for p in parts], ignore_index=True)
    clean = pd.concat([p[1] for p in parts], ignore_index=True)

    models = {}
    base = by_cell(clean, (clean["linear"] - clean["truth"]).abs())
    for name in ("linear", "hybrid", "boosting", "random_forest"):
        e = (clean[name] - clean["truth"]).abs()
        inside = e <= clean[name + "_half"]
        models[name] = {
            "mae": interval(by_cell(clean, e)),
            "mae_minus_linear": interval(by_cell(clean, e) - base),
            "rmse": float(np.sqrt(np.mean((clean[name] - clean["truth"]) ** 2))),
            "coverage": interval(by_cell(clean, inside)),
            "worst_cell_coverage": float(by_cell(clean, inside).min()),
            "median_half_width": float(clean[name + "_half"].median()),
        }

    bad = table[table["family"] != "clean"]
    good = table[table["family"] == "clean"]
    target = by_cell(bad, bad["both"]).mean()
    limits = {k: threshold(bad, c, target) for k, c in (("width", "half"), ("risk", "risk"))}
    masks = lambda t, lim: {  # noqa: E731
        "both": t["both"].to_numpy(),
        "width": (t["half"] <= lim["width"]).to_numpy(),
        "risk": (t["risk"] <= lim["risk"]).to_numpy(),
    }
    primary = {"limits": limits, "corrupted": compare(bad, masks(bad, limits)),
               "clean": compare(good, masks(good, limits))}  # fmt: skip
    # Secondary, not in the protocol: match the answer rate on CLEAN records instead.
    clean_target = by_cell(good, good["both"]).mean()
    limits2 = {
        k: threshold(good, c, clean_target) for k, c in (("width", "half"), ("risk", "risk"))
    }
    secondary = {"limits": limits2, "corrupted": compare(bad, masks(bad, limits2)),
                 "clean": compare(good, masks(good, limits2))}  # fmt: skip

    flagged = table["history"] > table["history_limit"]
    testable = table["history"].notna()
    error = (table["value"] - table["truth"]).abs()
    hist = {
        "limits_by_fold": [p[2] for p in parts],
        "false_alarm": interval(by_cell(good[testable[good.index]], flagged[good.index][testable])),
        "families": {},
    }
    for f in FAMILY_IDS:
        rows = []
        for level in range(1, 6):
            t = bad[(bad["family"] == f) & (bad["level"] == level)]
            t = t[testable[t.index]]
            silent = t["both"] & (error[t.index] > t["half"])
            rows.append({
                "level": level, "size": batteryc.FAMILIES[f].levels[level - 1],
                "recall": interval(by_cell(t, flagged[t.index])) if len(t) else None,
                "silent_miss_before": interval(by_cell(t, silent)) if len(t) else None,
                "silent_miss_after": interval(by_cell(t, silent & ~flagged[t.index]))
                if len(t) else None,
            })  # fmt: skip
        hist["families"][f] = {"name": batteryc.FAMILIES[f].name, "by_level": rows}

    names = [*(k for k, c in CHECKS.items() if not c.needs_reference), "half_width"]
    result = {
        "cells": int(table["cell"].nunique()),
        "corrupted_cases": len(bad),
        "models": models,
        "risk_gate": {"matched_on_corrupted": primary, "matched_on_clean": secondary,
                      "mean_weights": dict(zip(names, np.mean([p[3] for p in parts], 0).tolist(),
                                               strict=True))},
        "history": hist,
    }  # fmt: skip
    (out / "metrics.json").write_text(json.dumps(result, allow_nan=False), encoding="utf-8")
    path = write_manifest(
        out, experiment_id="E07", seed=pipeline.FOLD_SEED,
        config=CONFIG.model_dump() | {"calibration_corruption_seed": CALIBRATION_SEED},
        is_synthetic=False,
        inputs=[isu.PROCESSED / "records.csv", isu.PROCESSED / "telemetry.npz"],
        limitations=[
            "Development evidence: the same 24 cells were already used in step 2.",
            "Real recordings with SIMULATED faults; most severities are illustrative.",
            "The comparison matched on clean records was added after the protocol.",
        ],
    )  # fmt: skip
    print(json.loads(path.read_text(encoding="utf-8"))["run_id"])


if __name__ == "__main__":
    main()
