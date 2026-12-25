"""E09: frozen step 2 models on two NCM 18650 cells from another laboratory.

Protocol: docs/decisions/0003-step3-protocol.md
Run: uv run python experiments/E09_external/run.py --bundles artifacts/E02 --out artifacts/E09
"""

import argparse
import json
from collections import Counter
from pathlib import Path

import numpy as np

from healthhalo import zhu
from healthhalo.gate import GateConfig, decide
from healthhalo.manifest import sha256, write_manifest
from healthhalo.pipeline import Bundle
from healthhalo.quality import inspect
from healthhalo.telemetry import window_features
from healthhalo.trust import within_scope


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--bundles", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    source = json.loads((zhu.RAW / "SOURCE.json").read_text(encoding="utf-8"))
    bundles = [
        Bundle.from_dict(d)
        for d in json.loads((args.bundles / "bundles.json").read_text(encoding="utf-8"))
    ]
    config = GateConfig()
    result = {"rated_ah": zhu.RATED_AH, "cells": {}}
    for f in source["files"]:
        path = zhu.RAW / f["file"]
        if sha256(path) != f["sha256"]:
            raise SystemExit(f"{path} has changed since download")
        runs = zhu.discharges(path)
        truth = np.array([c / zhu.RATED_AH for _, c, _ in runs])
        values, halves, decisions, scoped, fired = [], [], [], [], Counter()
        for _, _, tel in runs:
            x = window_features(tel, zhu.RATED_AH)
            for b in bundles:
                v, s = b.model.predict(x[None])
                half = float(b.quantile * s[0])
                findings = inspect(
                    tel,
                    x,
                    b.limits,
                    rated_ah=zhu.RATED_AH,
                    reference_a=-zhu.RATED_AH / 2,
                    abstain_ratio=config.abstain_ratio,
                    missing_abstain=config.missing_abstain,
                    use_reference=False,
                )
                verdict = decide(
                    in_scope=True,
                    window_covered=True,
                    half_width=half,
                    findings=findings,
                    config=config,
                )
                values.append(float(v[0]))
                halves.append(half)
                decisions.append(verdict.decision.value)
                fired.update(q.check for q in findings)
                fired.update(["width"] * (half > config.max_half_width))
                scoped.append(
                    verdict.decision.value if within_scope(tel, zhu.RATED_AH) else "ABSTAIN"
                )
        t = np.repeat(truth, len(bundles))
        v, h = np.array(values), np.array(halves)
        n = len(decisions)
        result["cells"][f["file"]] = {
            "cycles": len(runs), "assessments": n,
            "soh_range": [float(truth.min()), float(truth.max())],
            "mae": float(np.abs(v - t).mean()), "bias": float((v - t).mean()),
            "coverage": float((np.abs(v - t) <= h).mean()),
            "median_half_width": float(np.median(h)),
            "decisions": {k: c / n for k, c in Counter(decisions).items()},
            "decisions_with_scope_check": {k: c / n for k, c in Counter(scoped).items()},
            "share_fired": {k: c / n for k, c in fired.most_common()},
        }  # fmt: skip
    (args.out / "metrics.json").write_text(json.dumps(result, allow_nan=False), encoding="utf-8")
    write_manifest(
        args.out, experiment_id="E09", seed=20261225, config=config.model_dump(), is_synthetic=False,
        inputs=[args.bundles / "bundles.json", *(zhu.RAW / f["file"] for f in source["files"])],
        limitations=[
            "Two cells: a case study, not a validation of accuracy.",
            "The label comes from the same discharge as the input.",
            "Discharge rate, cell size, chemistry and laboratory all differ from training.",
        ],
    )  # fmt: skip
    print(json.dumps(result, indent=1))


if __name__ == "__main__":
    main()
