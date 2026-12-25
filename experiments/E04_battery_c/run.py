"""E04: Battery-C pilot. Corrupt held-out records, then measure detection and silent failure.

Protocol: docs/decisions/0002-step2-protocol.md
Run: uv run python experiments/E04_battery_c/run.py --out artifacts/E04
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
from healthhalo.models import Forest, group_conformal_quantile
from healthhalo.quality import CHECKS
from healthhalo.telemetry import window_features

SEEDS = (0, 1, 2)
LARGE, HARM = 0.10, 0.05
FAMILY_IDS = list(batteryc.FAMILIES)
CONFIG = GateConfig(use_current_reference=True)
POLICIES = ("never", "width", "quality", "both", "both_ref")


def run_fold(index: int) -> pd.DataFrame:
    records = isu.load()
    split = pipeline.folds(records)[index]
    parts = pipeline.split_records(records, split)
    bundle = pipeline.fit(records, split, CONFIG)
    x, y, g = pipeline.design(parts["train"])
    forest = Forest().fit(x, y, g)
    x, y, g = pipeline.design(parts["calibration"])
    v, s = forest.predict(x)
    forest_q = group_conformal_quantile(np.abs(v - y) / s, g, CONFIG.nominal_coverage)

    variants = [("clean", 0, 0)]
    variants += [(f, lv, sd) for f in FAMILY_IDS for lv in range(1, 6) for sd in SEEDS]
    rows, features = [], []
    for r in parts["test"]:
        if r.quarantine:
            continue
        for family, level, seed in variants:
            tel, onset = r.telemetry, 0.0
            if level:
                key = [seed, FAMILY_IDS.index(family), level, r.rpt, *r.cell_id.encode()]
                made = batteryc.corrupt(tel, family, level, np.random.default_rng(key))
                tel, onset = made.telemetry, made.onset_s
            o = pipeline.assess(bundle, tel, CONFIG)
            base = [f for f in o.findings if not CHECKS[f.check].needs_reference]
            first = min((f.detected_at_s for f in base), default=np.nan)
            rows.append(
                (
                    r.cell_id,
                    r.rpt,
                    family,
                    level,
                    seed,
                    r.soh,
                    np.nan if o.value is None else o.value,
                    np.nan if o.half_width is None else o.half_width,
                    len(base) > 0,
                    any(f.severity == "ABSTAIN" for f in base),
                    len(o.findings) > 0,
                    any(f.severity == "ABSTAIN" for f in o.findings),
                    max(0.0, first - onset),
                )  # fmt: skip
            )
            f = window_features(tel, isu.RATED_AH)
            features.append([np.nan] * 3 if f is None else f)
    table = pd.DataFrame(rows, columns=["cell", "rpt", "family", "level", "seed", "truth", "value",
        "half", "warn", "stop", "warn_ref", "stop_ref", "latency"])  # fmt: skip
    x = np.array(features)
    ok = np.isfinite(x).all(1)
    fv, fs = np.full(len(x), np.nan), np.full(len(x), np.nan)
    fv[ok], fs[ok] = forest.predict(x[ok])
    return table.assign(forest_value=fv, forest_half=forest_q * fs)


def decisions(t: pd.DataFrame, half: str) -> dict[str, tuple[np.ndarray, np.ndarray]]:
    """Per policy: (answered at all, answered as NORMAL)."""
    covered = t[half].notna().to_numpy()
    narrow = covered & (t[half] <= CONFIG.max_half_width).to_numpy()
    go, clean = ~t["stop"].to_numpy(), ~t["warn"].to_numpy()
    go_ref, clean_ref = ~t["stop_ref"].to_numpy(), ~t["warn_ref"].to_numpy()
    return {
        "never": (covered, covered),
        "width": (narrow, narrow),
        "quality": (covered & go, covered & clean),
        "both": (narrow & go, narrow & clean),
        "both_ref": (narrow & go_ref, narrow & clean_ref),
    }


def by_cell(t: pd.DataFrame, values) -> pd.Series:
    """Mean within each cell first, so long-lived cells do not dominate."""
    return pd.Series(np.asarray(values, float), index=t.index).groupby(t["cell"]).mean()


def interval(per_cell: pd.Series) -> dict:
    x = per_cell.dropna().to_numpy()
    if not len(x):
        return {"value": None, "ci95": None}
    draws = np.random.default_rng(0).integers(0, len(x), (4000, len(x)))
    lo, hi = np.percentile(x[draws].mean(1), [2.5, 97.5])
    return {"value": float(x.mean()), "ci95": [float(lo), float(hi)]}


def summarise(t: pd.DataFrame, value: str, half: str) -> dict:
    error = (t[value] - t["truth"]).abs()
    miss = (error > t[half]) & t[half].notna()
    large = error > LARGE
    out = {
        "interval_coverage": interval(by_cell(t, (~miss).where(t[half].notna()))),
        "mae": interval(by_cell(t, error)),
        "harmful": interval(by_cell(t, t["harmful"])),
        "policies": {},
    }
    for name, (answered, normal) in decisions(t, half).items():
        out["policies"][name] = {
            "answered": interval(by_cell(t, answered)),
            "normal": interval(by_cell(t, normal)),
            "silent_miss": interval(by_cell(t, miss & normal)),
            "silent_large": interval(by_cell(t, large & normal)),
            "answered_large": interval(by_cell(t, large & answered)),
        }
    return out


def matched_width(t: pd.DataFrame) -> dict:
    """H4: tighten the width limit until it answers NORMAL as often as `both`, then compare."""
    both = decisions(t, "half")["both"][1]
    target = by_cell(t, both).mean()
    lo, hi = 0.0, float(t["half"].max())
    for _ in range(40):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if by_cell(t, t["half"] <= mid).mean() < target else (lo, mid)
    narrow = (t["half"] <= hi).to_numpy()
    error = (t["value"] - t["truth"]).abs().to_numpy()
    out = {"normal_rate": float(target), "width_limit": hi}
    for name, bad in (
        ("silent_miss", error > t["half"].to_numpy()),
        ("silent_large", error > LARGE),
    ):
        a, b = by_cell(t, bad & narrow), by_cell(t, bad & both)
        out[name] = {"width": interval(a), "both": interval(b), "width_minus_both": interval(a - b)}
    return out


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    out = parser.parse_args().out
    out.mkdir(parents=True, exist_ok=False)
    with ProcessPoolExecutor(max_workers=6) as pool:
        table = pd.concat(pool.map(run_fold, range(pipeline.N_FOLDS)), ignore_index=True)

    clean = table[table["family"] == "clean"].set_index(["cell", "rpt"])["value"]
    before = clean.reindex(pd.MultiIndex.from_frame(table[["cell", "rpt"]])).to_numpy()
    table["harmful"] = ((table["value"] - before).abs() > HARM) | table["value"].isna()
    clean_warn = table[table["family"] == "clean"].set_index(["cell", "rpt"])["warn"]
    # Latency counts only alarms after onset on records that were quiet when clean.
    quiet = ~clean_warn
    quiet = quiet.reindex(pd.MultiIndex.from_frame(table[["cell", "rpt"]])).to_numpy()
    table["latency"] = table["latency"].where(quiet & (table["latency"] >= 0))
    table.to_csv(out / "cases.csv.gz", index=False, float_format="%.6g")

    clean_t = table[table["family"] == "clean"]
    false_alarm = {k: interval(by_cell(clean_t, clean_t[c]))
                   for k, c in (("base", "warn"), ("with_reference", "warn_ref"))}  # fmt: skip
    result = {
        "battery_c_version": batteryc.VERSION,
        "cells": int(table["cell"].nunique()),
        "clean_records": len(clean_t),
        "corrupted_cases": len(table) - len(clean_t),
        "false_alarm": false_alarm,
        "clean": summarise(clean_t, "value", "half"),
        "clean_forest": summarise(clean_t, "forest_value", "forest_half"),
        "families": {},
    }
    corrupted = table[table["family"] != "clean"]
    result["overall"] = summarise(corrupted, "value", "half")
    result["overall_forest"] = summarise(corrupted, "forest_value", "forest_half")
    result["matched_answer_rate"] = matched_width(corrupted)
    for fid, spec in batteryc.FAMILIES.items():
        t = corrupted[corrupted["family"] == fid]
        harmful = t[t["harmful"]]
        entry = {
            "name": spec.name, "channel": spec.channel, "unit": spec.unit,
            "levels": spec.levels, "sourced_levels": spec.sourced_levels, "source": spec.source,
            "harmful_cases": len(harmful),
            "silent_share_of_harmful": {
                p: float(decisions(harmful, "half")[p][1].mean()) if len(harmful) else None
                for p in POLICIES
            },
            "by_level": [],
        }  # fmt: skip
        for level in range(1, 6):
            u = t[t["level"] == level]
            recall = interval(by_cell(u, u["warn"]))
            per_seed = [float(by_cell(s, s["warn"]).mean()) for _, s in u.groupby("seed")]
            fa = false_alarm["base"]["value"]
            hit = u["latency"].dropna()
            entry["by_level"].append(
                {
                    "level": level,
                    "size": spec.levels[level - 1],
                    "recall": recall,
                    "recall_with_reference": interval(by_cell(u, u["warn_ref"])),
                    "recall_sd_over_seeds": float(np.std(per_seed, ddof=1)),
                    "precision_equal_mix": recall["value"] / (recall["value"] + fa)
                    if recall["value"] + fa
                    else None,
                    "median_latency_s": float(hit.median()) if len(hit) else None,
                    **summarise(u, "value", "half"),
                }  # fmt: skip
            )
        result["families"][fid] = entry

    answered, normal = decisions(table, "half")["both"]
    grade = np.where(~answered, "D", np.where(normal, "B", "C"))
    error = (table["value"] - table["truth"]).abs()
    result["error_by_grade"] = {
        k: {"cases": int((grade == k).sum()), "mae": float(error[grade == k].mean()),
            "share_large": float((error[grade == k] > LARGE).mean())}
        for k in "BCD"
    }  # fmt: skip

    # Records whose timestamps were already broken in the published data: real, not simulated.
    records = isu.load()
    natural = []
    for split in pipeline.folds(records):
        bundle = None
        for r in pipeline.split_records(records, split)["test"]:
            if r.quarantine:
                bundle = bundle or pipeline.fit(records, split, CONFIG)
                o = pipeline.assess(bundle, r.telemetry, GateConfig())
                natural.append({"cell": r.cell_id, "rpt": r.rpt, "problem": r.quarantine,
                                "decision": o.verdict.decision,
                                "checks": [f.check for f in o.findings]})  # fmt: skip
    result["natural_defects"] = natural
    (out / "metrics.json").write_text(
        json.dumps(result, allow_nan=False), encoding="utf-8", newline="\n"
    )
    path = write_manifest(
        out, experiment_id="E04", seed=pipeline.FOLD_SEED,
        config=CONFIG.model_dump() | {"corruption_seeds": SEEDS, "large_error": LARGE,
                                      "harm": HARM, "battery_c": batteryc.VERSION},
        is_synthetic=False,
        inputs=[isu.PROCESSED / "records.csv", isu.PROCESSED / "telemetry.npz"],
        limitations=[
            "Real cell recordings with SIMULATED faults; not evidence about real failed sensors.",
            "Most severity levels have no source and are illustrative.",
            "24 cells; exploratory comparisons without multiplicity correction.",
        ],
    )  # fmt: skip
    print(json.loads(path.read_text(encoding="utf-8"))["run_id"], len(table), "cases")


if __name__ == "__main__":
    main()
