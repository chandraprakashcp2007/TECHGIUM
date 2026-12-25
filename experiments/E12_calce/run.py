"""E12: frozen step 2 models on one CALCE LCO cell discharged at the same rate as the training data.

Protocol: docs/decisions/0004-external-and-detection-protocol.md
Run: uv run python experiments/E12_calce/run.py --bundles artifacts/E02 --out artifacts/E12
"""

import argparse
import json
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd

from healthhalo import batteries, calce
from healthhalo.gate import GateConfig, decide
from healthhalo.manifest import sha256, write_manifest
from healthhalo.pipeline import Bundle
from healthhalo.quality import inspect
from healthhalo.telemetry import window_features


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--bundles", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    path = calce.RAW / "CS2_8.zip"
    if sha256(path) != calce.SHA256:
        raise SystemExit(f"{path} is not the published file")
    bundles = [
        Bundle.from_dict(d)
        for d in json.loads((args.bundles / "bundles.json").read_text(encoding="utf-8"))
    ]
    config, catalogue = GateConfig(), batteries.load()
    refused = batteries.refusals(catalogue.get("CALCE-CS2"), catalogue.model_scope)
    runs, dropped = calce.discharges(path)
    rows, fired, uncovered = [], Counter(), 0
    for _, ah, tel in runs:
        x = window_features(tel, calce.RATED_AH)
        if x is None:
            uncovered += 1
            continue
        for fold, b in enumerate(bundles):
            v, s = b.model.predict(x[None])
            half = float(b.quantile * s[0])
            findings = inspect(
                tel, x, b.limits, rated_ah=calce.RATED_AH, reference_a=-calce.RATED_AH / 2,
                abstain_ratio=config.abstain_ratio, missing_abstain=config.missing_abstain,
                use_reference=False,
            )  # fmt: skip
            verdict = decide(in_scope=True, window_covered=True, half_width=half,
                             findings=findings, config=config)  # fmt: skip
            fired.update(q.check for q in findings)
            fired.update(["width"] * (half > config.max_half_width))
            rows.append((fold, ah / calce.RATED_AH, float(v[0]), half, verdict.decision.value))
    t = pd.DataFrame(rows, columns=["fold", "truth", "value", "half", "decision"])
    error = t["value"] - t["truth"]
    miss = error.abs() > t["half"]
    answered = t["decision"] != "ABSTAIN"
    result = {
        "cell": "CS2_8", "chemistry": "LCO/graphite", "rated_ah": calce.RATED_AH,
        "discharges": len(runs) - uncovered, "excluded": dropped | {"window not covered": uncovered},
        "soh_range": [float(t["truth"].min()), float(t["truth"].max())],
        "mae": float(error.abs().mean()), "rmse": float(np.sqrt((error**2).mean())),
        "bias": float(error.mean()), "coverage": float((~miss).mean()),
        "median_half_width": float(t["half"].median()),
        "gate_without_battery_rule": {
            "withheld": float((~answered).mean()),
            "decisions": {k: c / len(t) for k, c in Counter(t["decision"]).items()},
            "answered_mae": float(error[answered].abs().mean()) if answered.any() else None,
            "answered_outside_interval": float(miss[answered].mean()) if answered.any() else None,
            "share_fired": {k: c / len(t) for k, c in fired.most_common()},
        },
        "gate_with_battery_rule": {"withheld": 1.0 if refused else 0.0, "reasons": refused},
    }  # fmt: skip
    (args.out / "metrics.json").write_text(json.dumps(result, allow_nan=False), encoding="utf-8")
    write_manifest(
        args.out, experiment_id="E12", seed=20261225, config=config.model_dump(), is_synthetic=False,
        inputs=[args.bundles / "bundles.json", path],
        limitations=["One cell: a case study, not a validation of accuracy.",
                     "The label comes from the same discharge as the input.",
                     "Chemistry, size, laboratory and one-minute sampling differ from training."],
    )  # fmt: skip
    print(json.dumps(result, indent=1))


if __name__ == "__main__":
    main()
