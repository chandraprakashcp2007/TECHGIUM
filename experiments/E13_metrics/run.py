"""E13: detection, calibration and unfamiliar-data metrics from stored runs. Nothing is tuned.

Protocol: docs/decisions/0004-external-and-detection-protocol.md
Run: uv run python experiments/E13_metrics/run.py --cases artifacts/E04 --bundles artifacts/E02 --out artifacts/E13
"""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score

from healthhalo import batteryc, calce, isu, pipeline, zhu
from healthhalo.gate import GateConfig
from healthhalo.manifest import write_manifest
from healthhalo.models import Linear, group_conformal_quantile
from healthhalo.telemetry import window_features

NOMINAL = (0.5, 0.6, 0.7, 0.8, 0.9, 0.95)


def per_cell(t: pd.DataFrame, flag) -> float:
    """Cells count equally, however many tests they have."""
    return float(pd.Series(np.asarray(flag, float), index=t.index).groupby(t["cell"]).mean().mean())


def detection(faulty: pd.DataFrame, clean: pd.DataFrame, column: str) -> dict:
    if not len(faulty):
        return {"recall": None, "precision_at_equal_shares": None}
    recall, alarm = per_cell(faulty, faulty[column]), per_cell(clean, clean[column])
    total = recall + alarm
    return {"recall": recall, "precision_at_equal_shares": recall / total if total else None}


def answered(t: pd.DataFrame) -> dict:
    a = t[~t["withheld"]]
    e = (a["value"] - a["truth"]).abs()
    if not len(a):
        return {"withheld": 1.0, "mae": None, "rmse": None, "outside_interval": None}
    return {"withheld": per_cell(t, t["withheld"]), "mae": per_cell(a, e),
            "rmse": float(np.sqrt(per_cell(a, e**2))),
            "outside_interval": per_cell(a, e > a["half"]),
            "false_confidence": per_cell(t, ((t["value"] - t["truth"]).abs() > t["half"])
                                         & ~t["withheld"] & ~t["alarm"])}  # fmt: skip


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--cases", type=Path, required=True)
    parser.add_argument("--bundles", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    config = GateConfig()

    t = pd.read_csv(args.cases / "cases.csv.gz")
    t["withheld"] = t["stop"] | t["half"].isna() | (t["half"] > config.max_half_width)
    t["alarm"] = t["warn"] | t["withheld"]
    t["outside"] = ((t["value"] - t["truth"]).abs() > t["half"]) | t["value"].isna()
    clean, faulty = t[t["family"] == "clean"], t[t["family"] != "clean"]
    result = {
        "false_alarm": {k: per_cell(clean, clean[c]) for k, c in
                        (("sensor_check", "warn"), ("any_alarm", "alarm"), ("withheld", "withheld"))},
        "all_faults": detection(faulty, clean, "warn"),
        "harmful_faults": detection(faulty[faulty["harmful"]], clean, "warn"),
        "outside_interval_faults": detection(faulty[faulty["outside"]], clean, "alarm"),
        "answered_clean": answered(clean), "answered_faulty": answered(faulty), "families": {},
    }  # fmt: skip
    for fid, spec in batteryc.FAMILIES.items():
        f = faulty[faulty["family"] == fid]
        result["families"][fid] = {
            "name": spec.name, "harmful_cases": int(f["harmful"].sum()),
            "all": detection(f, clean, "warn"), "harmful": detection(f[f["harmful"]], clean, "warn"),
            "answered": answered(f),
            "recall_by_level": [detection(f[f["level"] == k], clean, "warn")["recall"]
                                for k in range(1, 6)],
        }  # fmt: skip

    # calibration curve on held-out cells
    records = isu.load()
    cover = {k: [] for k in NOMINAL}
    widths = {k: [] for k in NOMINAL}
    for split in pipeline.folds(records):
        parts = pipeline.split_records(records, split)
        model = Linear().fit(*pipeline.design(parts["train"]))
        x, y, g = pipeline.design(parts["calibration"])
        v, s = model.predict(x)
        xt, yt, gt = pipeline.design(parts["test"])
        vt, st = model.predict(xt)
        for k in NOMINAL:
            q = group_conformal_quantile(np.abs(v - y) / s, g, k)
            cover[k] += [(np.abs(vt - yt) <= q * st)[gt == c].mean() for c in np.unique(gt)]
            widths[k] += (q * st).tolist()
    result["calibration"] = [
        {"nominal": k, "coverage": float(np.mean(cover[k])),
         "median_half_width": float(np.median(widths[k])) if np.isfinite(widths[k]).all() else None}
        for k in NOMINAL
    ]  # fmt: skip

    # does the interval width tell unfamiliar cells from home cells?
    bundles = [pipeline.Bundle.from_dict(d) for d in
               json.loads((args.bundles / "bundles.json").read_text(encoding="utf-8"))]  # fmt: skip
    home = clean["half"].to_numpy()
    outside = {}
    for f in json.loads((zhu.RAW / "SOURCE.json").read_text(encoding="utf-8"))["files"]:
        outside["Zhu " + f["file"][:4]] = [
            window_features(d, zhu.RATED_AH) for _, _, d in zhu.discharges(zhu.RAW / f["file"])
        ]
    outside["CALCE CS2_8"] = [
        window_features(d, calce.RATED_AH) for _, _, d in calce.discharges()[0]
    ]
    result["unfamiliar_auroc"] = {}
    for name, xs in outside.items():
        x = np.array([a for a in xs if a is not None])
        half = np.concatenate([b.quantile * b.model.predict(x)[1] for b in bundles])
        labels = np.r_[np.zeros(len(home)), np.ones(len(half))]
        result["unfamiliar_auroc"][name] = float(roc_auc_score(labels, np.r_[home, half]))

    (args.out / "metrics.json").write_text(json.dumps(result, allow_nan=False), encoding="utf-8")
    write_manifest(
        args.out, experiment_id="E13", seed=20261225, config=config.model_dump(), is_synthetic=False,
        inputs=[args.cases / "cases.csv.gz", args.bundles / "bundles.json"],
        limitations=["All faults are simulated.",
                     "Precision assumes equal numbers of faulty and clean records.",
                     "Unfamiliar data is three cells from two laboratories."],
    )  # fmt: skip
    print(json.dumps({k: v for k, v in result.items() if k != "families"}, indent=1))
    for k, v in result["families"].items():
        print(k, v["name"], v["all"], v["harmful"], v["answered"].get("false_confidence"))


if __name__ == "__main__":
    main()
