"""E14: what does the Prediction Coherence Audit notice that the sensor checks miss?

Protocol: docs/decisions/0004-external-and-detection-protocol.md
Run: uv run python experiments/E14_coherence/run.py --cases artifacts/E04 --out artifacts/E14
"""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from healthhalo import batteryc, coherence, isu
from healthhalo.gate import GateConfig
from healthhalo.manifest import write_manifest


def share(t: pd.DataFrame, flag) -> float | None:
    if not len(t):
        return None
    return float(pd.Series(np.asarray(flag, float), index=t.index).groupby(t["cell"]).mean().mean())


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--cases", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    config = GateConfig()
    days = {(r.cell_id, r.rpt): r.days for r in isu.load()}
    t = pd.read_csv(args.cases / "cases.csv.gz")
    t["withheld"] = t["stop"] | t["half"].isna() | (t["half"] > config.max_half_width)
    clean = t[t["family"] == "clean"]
    history = {
        cell: sorted((days[cell, r.rpt], r.value, r.half) for r in g[~g["withheld"]].itertuples())
        for cell, g in clean.groupby("cell")
    }
    noticed = []
    for r in t.itertuples():
        day = days[r.cell, r.rpt]
        earlier = [h for h in history[r.cell] if h[0] < day]
        noticed.append(None if r.withheld or not earlier
                       else bool(coherence.check(earlier, (day, r.value, r.half))))  # fmt: skip
    t["noticed"] = noticed
    t = t[t["noticed"].notna()].assign(noticed=lambda d: d["noticed"].astype(bool))
    clean, faulty = t[t["family"] == "clean"], t[t["family"] != "clean"]
    silent = faulty[~faulty["warn"] & ((faulty["value"] - faulty["truth"]).abs() > faulty["half"])]
    result = {
        "clean_tests": len(clean), "false_alarm": share(clean, clean["noticed"]),
        "faulty_answered": len(faulty), "noticed": share(faulty, faulty["noticed"]),
        "sensor_checks_noticed": share(faulty, faulty["warn"]),
        "silent_wrong_cases": len(silent), "silent_wrong_noticed": share(silent, silent["noticed"]),
        "families": {},
    }  # fmt: skip
    for fid, spec in batteryc.FAMILIES.items():
        f, s = faulty[faulty["family"] == fid], silent[silent["family"] == fid]
        result["families"][fid] = {
            "name": spec.name, "noticed_at_level_5": share(f[f["level"] == 5], f[f["level"] == 5]["noticed"]),
            "silent_wrong_cases": len(s), "silent_wrong_noticed": share(s, s["noticed"]),
        }  # fmt: skip
    (args.out / "metrics.json").write_text(json.dumps(result, allow_nan=False), encoding="utf-8")
    write_manifest(
        args.out, experiment_id="E14", seed=20261225, config=config.model_dump(), is_synthetic=False,
        inputs=[args.cases / "cases.csv.gz"],
        limitations=["All faults are simulated and start at the audited test.",
                     "Only answered tests with at least one earlier accepted estimate are audited."],
    )  # fmt: skip
    print(json.dumps(result, indent=1))


if __name__ == "__main__":
    main()
