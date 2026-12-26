"""E15: why the models fail on outside cells, and whether a reference test helps. Exploratory.

Protocol: docs/decisions/0005-external-failure-protocol.md
Run: uv run python experiments/E15_external_failure/run.py --cases artifacts/E04 --out artifacts/E15
"""

import argparse
import json
from functools import partial
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score

from healthhalo import calce, isu, pipeline, zhu
from healthhalo.batteryc import FAMILIES, corrupt
from healthhalo.manifest import write_manifest
from healthhalo.models import (
    Boosting,
    Forest,
    Hybrid,
    Linear,
    MeanBaseline,
    WindowRatio,
    cell_weights,
    group_conformal_quantile,
)
from healthhalo.telemetry import window_features

FROZEN = (MeanBaseline, WindowRatio, Linear, Hybrid, Forest, Boosting)
MAX_HALF, NOMINAL = 0.15, 0.90
ADAPTED = ("unadapted", "last_capacity", "ratio_scaled", "linear_scaled", "linear_shifted")


def outside_cells() -> tuple[dict, dict, dict]:
    """Inputs and true SOH in time order. CALCE also appears split at its voltage jump."""
    out, levels = {}, {}
    for name, file in (("Zhu 25C", "CY25-05_1-3.csv"), ("Zhu 45C", "CY45-05_1-3.csv")):
        runs = zhu.discharges(zhu.RAW / file)
        levels[name] = np.array([level(t, zhu.RATED_AH) for _, _, t in runs])
        out[name] = (np.array([window_features(t, zhu.RATED_AH) for _, _, t in runs]),
                     np.array([c / zhu.RATED_AH for _, c, _ in runs]))  # fmt: skip
    runs = calce.discharges()[0]
    x = np.array([window_features(t, calce.RATED_AH) for _, _, t in runs])
    y = np.array([c / calce.RATED_AH for _, c, _ in runs])
    out["CALCE CS2_8"] = (x, y)
    levels["CALCE CS2_8"] = np.array([level(t, calce.RATED_AH) for _, _, t in runs])
    middle = np.array([voltage_at_half(t, c) for _, c, t in runs])
    n = len(x)
    gain = [k * (n - k) * (middle[k:].mean() - middle[:k].mean()) ** 2 if 5 < k < n - 5 else 0
            for k in range(n)]  # fmt: skip
    jump = int(np.argmax(gain))
    out["CALCE before jump"] = (x[:jump], y[:jump])
    out["CALCE after jump"] = (x[jump:], y[jump:])
    facts = {"date_before": runs[jump - 1][0], "date_after": runs[jump][0],
             "half_discharge_v_before": float(np.median(middle[:jump])),
             "half_discharge_v_after": float(np.median(middle[jump:])),
             "tests_before": jump, "tests_after": len(x) - jump}  # fmt: skip
    return out, facts, levels


def voltage_at_half(tel, ah: float) -> float:
    amps = -tel.i
    q = np.concatenate([[0], np.cumsum((amps[1:] + amps[:-1]) / 2 * np.diff(tel.t))]) / 3600
    return float(np.interp(ah / 2, q, tel.v))


def level(tel, rated_ah: float) -> float:
    """Mean voltage while 5% to 15% of rated capacity is delivered."""
    ok = np.isfinite(tel.v) & np.isfinite(tel.i)
    t, v, amps = tel.t[ok], tel.v[ok], -tel.i[ok]
    q = np.concatenate([[0], np.cumsum((amps[1:] + amps[:-1]) / 2 * np.diff(t))]) / 3600
    return float(np.interp(np.linspace(0.05, 0.15, 11) * rated_ah, q, v).mean())


def voltage_step_check(records, outside_levels: dict) -> dict:
    """Does the change since the previous test expose a voltage or current offset?"""
    usable = [r for r in records if not r.quarantine]
    pairs = [(a, b) for a, b in zip(usable, usable[1:], strict=False) if a.cell_id == b.cell_id]
    before = np.array([level(a.telemetry, isu.RATED_AH) for a, _ in pairs])
    after = np.array([level(b.telemetry, isu.RATED_AH) for _, b in pairs])
    cells = np.array([a.cell_id for a, _ in pairs])
    limits, clean, faulty = np.zeros(len(pairs)), np.zeros(len(pairs), bool), {}
    fold_limits = []
    for split in pipeline.folds(records):
        train, test = np.isin(cells, split.splits["train"]), np.isin(cells, split.splits["test"])
        change = np.abs(after - before)[train]
        w = cell_weights(cells[train])
        order = np.argsort(change)
        limit = float(change[order][np.searchsorted(np.cumsum(w[order]), 0.99)])
        fold_limits.append(limit)
        limits[test] = limit
    clean = np.abs(after - before) > limits
    per_cell = lambda a: float(cell_weights(cells) @ a)  # noqa: E731
    for family in ("F04V", "F04I", "F05I"):
        rates = []
        for k in range(1, 6):
            rng = np.random.default_rng(20261226 + k)
            seen = [level(corrupt(b.telemetry, family, k, rng).telemetry, isu.RATED_AH)
                    for _, b in pairs]  # fmt: skip
            rates.append(per_cell(np.abs(np.array(seen) - before) > limits))
        faulty[FAMILIES[family].name] = rates
    typical = float(np.median(fold_limits))
    return {"pairs": len(pairs), "limits_v": fold_limits, "false_alarm": per_cell(clean),
            "noticed_by_level": faulty,
            "outside": {n: {"flagged_tests": int((np.abs(np.diff(v)) > typical).sum()),
                            "tests": len(v) - 1, "largest_step_v": float(np.abs(np.diff(v)).max())}
                        for n, v in outside_levels.items()}}  # fmt: skip


def score(value, truth, half=None) -> dict:
    e = value - truth
    out = {"n": len(e), "mae": np.abs(e).mean(), "rmse": np.sqrt((e**2).mean()), "bias": e.mean()}
    if half is not None:
        half = np.broadcast_to(half, e.shape)
        out |= {"coverage": (np.abs(e) <= half).mean(), "median_half_width": np.median(half)}
    return {k: (int(v) if k == "n" else float(v) if np.isfinite(v) else None)
            for k, v in out.items()}  # fmt: skip


def coral(x: np.ndarray, target: np.ndarray, source: np.ndarray) -> np.ndarray:
    """Whiten with the target's covariance and colour with the source's, lightly regularised."""

    def root(c, power):
        w, u = np.linalg.eigh(c + 1e-3 * np.trace(c) / 3 * np.eye(3))
        return u @ np.diag(w**power) @ u.T

    a = root(np.cov(target.T), -0.5) @ root(np.cov(source.T), 0.5)
    return (x - target.mean(0)) @ a + source.mean(0)


def adapt(method: str, ratio, linear, x, y, k: int) -> np.ndarray:
    """Predictions for tests k, k+1, ... after the first k tests were measured."""
    if method == "last_capacity":
        return np.full(len(x) - k, y[k - 1])
    model = ratio if method == "ratio_scaled" else linear
    p = model.predict(x)[0]
    if method == "unadapted":
        return p[k:]
    if method == "linear_shifted":
        return p[k:] + (y[:k] - p[:k]).mean()
    return p[k:] * (y[:k] / p[:k]).mean()


def by_cell(records):
    x, y, g = pipeline.design(records)
    return {c: (x[g == c], y[g == c]) for c in np.unique(g)}


def interval(a: np.ndarray, rng) -> list[float]:
    means = a[rng.integers(0, len(a), (4000, len(a)))].mean(1)
    return [float(q) for q in np.percentile(means, [2.5, 97.5])]


def width_as_warning(path: Path) -> dict:
    """AUROC of the interval half-width for a miss and for a large error. 0.5 is chance."""
    t = pd.read_csv(path)
    t = t[t["value"].notna() & np.isfinite(t["half"])]
    error = (t["value"] - t["truth"]).abs()
    groups = {"clean": t["family"] == "clean", "all faults": t["family"] != "clean",
              "current bias and gain": t["family"].isin(["F04I", "F05I"])}  # fmt: skip
    return {n: {"cases": int(k.sum()),
                "auroc_miss": float(roc_auc_score(error[k] > t["half"][k], t["half"][k])),
                "auroc_error_over_10_points": float(roc_auc_score(error[k] > 0.1, t["half"][k]))}
            for n, k in groups.items()}  # fmt: skip


def label_consistency(cells: int = 6) -> dict:
    """C/2 capacity of the raw recording against the C/5 label, both over rated capacity."""
    difference = []
    for path in sorted(isu.RAW.glob("G*.json"), key=lambda p: p.stat().st_size)[:cells]:
        data = json.loads(json.loads(path.read_text(encoding="utf-8")))
        trace = data["QV_discharge_C_2"]
        for k, label in enumerate(data["capacity_discharge_C_5"]):
            if isinstance(label, list) or not trace["V"][k]:
                continue
            t = np.array(trace["t"][k], "datetime64[ms]").astype(float) / 3.6e6
            i = -np.array(trace["I"][k], float)
            difference.append((np.sum((i[1:] + i[:-1]) / 2 * np.diff(t)) - label) / isu.RATED_AH)
    d = np.array(difference)
    return {"cells": cells, "tests": len(d), "median": float(np.median(d)),
            "p5": float(np.percentile(d, 5)), "p95": float(np.percentile(d, 95))}  # fmt: skip


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--cases", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    rng = np.random.default_rng(20261226)
    records = isu.load()
    x, y, g = pipeline.design(records)
    outside, jump, levels = outside_cells()
    result = {"calce_jump": jump, "label_c2_minus_c5": label_consistency(),
              "width_as_warning": width_as_warning(args.cases / "cases.csv.gz"),
              "voltage_step": voltage_step_check(records, levels)}  # fmt: skip

    share = {"ISU-ILCC": x.sum(1) / y} | {n: a.sum(1) / b for n, (a, b) in outside.items()}
    bands = {"ISU-ILCC": x / y[:, None]} | {n: a / b[:, None] for n, (a, b) in outside.items()}
    result["window_share_of_capacity"] = {
        n: {"mean": float(s.mean()), "sd": float(s.std()), "bands": bands[n].mean(0).tolist()}
        for n, s in share.items()
    }  # fmt: skip

    # leakage: what a careless random-row split would have claimed
    order = rng.permutation(len(y))
    parts = np.array_split(order, 6)
    leaky = np.empty(len(y))
    for p in parts:
        rest = np.setdiff1d(order, p)
        leaky[p] = Forest().fit(x[rest], y[rest], g[rest]).predict(x[p])[0]
    result["leakage"] = {"forest_random_rows_mae": float(np.abs(leaky - y).mean())}

    frozen = {n: {m.name: [] for m in FROZEN} for n in outside}
    aligned = {n: [] for n in outside}
    home: dict = {}
    far = {n: {} for n in outside}
    honest = []
    for split in pipeline.folds(records):
        parts = pipeline.split_records(records, split)
        train = pipeline.design(parts["train"])
        fitted = {m.name: m().fit(*train) for m in FROZEN}
        cal, test = by_cell(parts["calibration"]), by_cell(parts["test"])
        honest += [np.abs(fitted["random_forest"].predict(a)[0] - b) for a, b in test.values()]
        for n, (a, _) in outside.items():
            for m, model in fitted.items():
                frozen[n][m].append(model.predict(a)[0])
            aligned[n].append(fitted["linear"].predict(coral(a, a[:10], train[0]))[0])
        for k in (1, 3):
            for method in ADAPTED:
                run = partial(adapt, method, fitted["window_ratio"], fitted["linear"], k=k)
                errors = {c: np.abs(run(a, b) - b[k:]) for c, (a, b) in cal.items() if len(b) > k}
                scores = np.concatenate(list(errors.values()))
                groups = np.concatenate([[c] * len(e) for c, e in errors.items()])
                q = group_conformal_quantile(scores, groups, NOMINAL)
                for c, (a, b) in test.items():
                    if len(b) > k:
                        home.setdefault((method, k), {})[c] = (run(a, b), b[k:], q, b[k - 1])
                for n, (a, b) in outside.items():
                    far[n].setdefault((method, k), []).append((run(a, b), b[k:], q, b[k - 1]))
    result["leakage"]["forest_unseen_cells_mae"] = float(np.concatenate(honest).mean())
    result["frozen"] = {
        n: {m: score(np.concatenate(p), np.tile(outside[n][1], len(p))) for m, p in ms.items()}
        | {"linear_coral_unlabelled": score(np.concatenate(aligned[n]), np.tile(outside[n][1], 6))}
        for n, ms in frozen.items()
    }  # fmt: skip

    # trained with the other outside cells
    result["other_outside_cells"] = {}
    whole = {n: outside[n] for n in ("Zhu 25C", "Zhu 45C", "CALCE CS2_8")}
    for n, (a, b) in whole.items():
        others = {k: v for k, v in whole.items() if k != n}
        px = np.concatenate([x, *(v[0] for v in others.values())])
        py = np.concatenate([y, *(v[1] for v in others.values())])
        pg = np.concatenate([g, *([k] * len(v[1]) for k, v in others.items())])
        r = {f"pooled_{m.name}": score(m().fit(px, py, pg).predict(a)[0], b)
             for m in (WindowRatio, Linear)}  # fmt: skip
        if n.startswith("Zhu"):
            twin = "Zhu 45C" if n == "Zhu 25C" else "Zhu 25C"
            tx, ty = whole[twin]
            model = WindowRatio().fit(tx, ty, np.array([twin] * len(ty)))
            r["other_zhu_cell_window_ratio"] = score(model.predict(a)[0], b)
        result["other_outside_cells"][n] = r

    def judged(items) -> dict:
        """Pooled per-cell means, with the fixed withholding rule."""
        rows = []
        for v, t, q, reference in items:
            answered = (q <= MAX_HALF) & (v <= reference + q)
            e = np.abs(v - t)
            rows.append([e.mean(), (e**2).mean(), (v - t).mean(), (e <= q).mean(), q,
                         1 - answered.mean(), e[answered].mean() if answered.any() else np.nan,
                         (answered & (e > q)).mean()])  # fmt: skip
        r = np.array(rows)
        m = [np.nanmean(c) if np.isfinite(c).any() else np.nan for c in r.T]
        names = ("mae", "mse", "bias", "coverage", "half_width", "withheld", "mae_answered",
                 "false_confidence")  # fmt: skip
        d = {k: float(v) if np.isfinite(v) else None for k, v in zip(names, m, strict=True)}
        d["rmse"] = float(np.sqrt(d.pop("mse")))
        return d

    result["one_reference"] = {"ISU-ILCC held-out cells": {}, **{n: {} for n in outside}}
    for (method, k), cells in home.items():
        d = judged(cells.values())
        e = np.array([np.abs(v - t).mean() for v, t, _, _ in cells.values()])
        base = np.array([np.abs(home["last_capacity", k][c][0] - home["last_capacity", k][c][1]).mean()
                         for c in cells])  # fmt: skip
        d |= {"cells": len(e), "mae_ci": interval(e, rng), "worst_cell_mae": float(e.max()),
              "difference_from_last_capacity": float((e - base).mean()),
              "difference_ci": interval(e - base, rng)}  # fmt: skip
        result["one_reference"]["ISU-ILCC held-out cells"][f"{method}_k{k}"] = d
    for n, runs in far.items():
        for (method, k), items in runs.items():
            result["one_reference"][n][f"{method}_k{k}"] = judged(items)

    (args.out / "metrics.json").write_text(json.dumps(result, allow_nan=False), encoding="utf-8")
    write_manifest(
        args.out, experiment_id="E15", seed=20261226, is_synthetic=False,
        config={"max_half_width": MAX_HALF, "nominal": NOMINAL},
        inputs=[args.cases / "cases.csv.gz", isu.PROCESSED / "telemetry.npz", calce.RAW / "CS2_8.zip",
                *sorted(zhu.RAW.glob("*.csv"))],
        limitations=["Exploratory: the outside cells had been inspected before.",
                     "Three outside cells from two laboratories.",
                     "Outside labels come from the same discharge as the input."],
    )  # fmt: skip
    print(json.dumps(result, indent=1))


if __name__ == "__main__":
    main()
