"""SYNTHETIC battery ageing data for testing the pipeline. Not evidence about real batteries.

Equations and parameter status: docs/synthetic-data-spec.md. Every parameter is an invented,
illustrative value chosen for plausible shape; none is fitted to a real cell.
"""

from __future__ import annotations

import csv
from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np

from healthhalo.manifest import write_manifest
from healthhalo.schema import CellMeta

WATERMARK = "SYNTHETIC"
V_CUTOFF = 3.0


@dataclass(frozen=True)
class SynthConfig:
    seed: int = 0
    n_conditions: int = 6
    cells_per_condition: int = 4
    weeks: int = 40
    rpt_every_weeks: int = 4
    rated_capacity_ah: float = 0.25
    rpt_c_rate: float = 0.5
    sample_interval_s: float = 30.0
    ambient_c: float = 30.0
    label_noise_ah: float = 0.001  # sd of RPT capacity error
    voltage_noise_v: float = 0.001
    current_noise_a: float = 0.0002
    temperature_noise_c: float = 0.1

    def __post_init__(self) -> None:
        positive = ("n_conditions", "cells_per_condition", "weeks", "rpt_every_weeks",
                    "rated_capacity_ah", "rpt_c_rate", "sample_interval_s")  # fmt: skip
        for name in positive:
            if getattr(self, name) <= 0:
                raise ValueError(f"{name} must be positive")


@dataclass
class SynthData:
    config: SynthConfig
    cells: list[CellMeta] = field(default_factory=list)
    conditions: list[dict] = field(default_factory=list)
    rpt: list[dict] = field(default_factory=list)  # what an experimenter would record
    truth: list[dict] = field(default_factory=list)  # never a model input
    timeseries: list[dict] = field(default_factory=list)


def ocv(soc: np.ndarray) -> np.ndarray:
    """Invented monotone open-circuit voltage curve, 3.0 V to about 4.2 V."""
    return 3.0 + 0.45 * (1 - np.exp(-12 * soc)) + 0.75 * soc


_SOC = np.linspace(0, 1, 4001)
_OCV = ocv(_SOC)


def discharge_capacity(internal_ah: float, resistance: float, current: float) -> float:
    """Charge delivered before terminal voltage reaches the cutoff."""
    soc_end = float(np.interp(V_CUTOFF + current * resistance, _OCV, _SOC))
    return internal_ah * (1 - soc_end)


def generate(config: SynthConfig) -> SynthData:
    data = SynthData(config)
    current = config.rpt_c_rate * config.rated_capacity_ah
    streams = np.random.SeedSequence(config.seed).spawn(config.n_conditions)
    for g, stream in enumerate(streams, 1):
        group_stream, *cell_streams = stream.spawn(config.cells_per_condition + 1)
        rng = np.random.default_rng(group_stream)
        charge_c, dod = float(rng.uniform(0.5, 3.0)), float(rng.uniform(0.3, 1.0))
        group_effect = float(rng.normal(0, 0.10))  # shared: cells in a condition correlate
        condition = f"C{g:02d}"
        data.conditions.append(
            {"condition_id": condition, "charge_c_rate": charge_c, "depth_of_discharge": dod}
        )
        for c, cell_stream in enumerate(cell_streams, 1):
            rng = np.random.default_rng(cell_stream)
            cid = f"SYN-{condition}-{c:02d}"
            data.cells.append(
                CellMeta(
                    cell_id=cid,
                    dataset_id="SYN-v1",
                    is_synthetic=True,
                    chemistry="SYNTHETIC-NMC-LIKE",
                    condition_id=condition,
                    rated_capacity_ah=config.rated_capacity_ah,
                )  # fmt: skip
            )
            q0 = config.rated_capacity_ah * float(rng.normal(1.04, 0.01))
            r0 = 0.15 * float(rng.lognormal(0, 0.05))
            rate = 0.05 * (0.4 + 0.3 * charge_c + 0.8 * dod)
            rate *= float(np.exp(group_effect + rng.normal(0, 0.08)))
            knee = float(rng.uniform(20, 60))
            for week in range(0, config.weeks + 1, config.rpt_every_weeks):
                loss = rate * (week / 20) ** 0.75 + 0.0004 * max(0.0, week - knee) ** 2
                internal = q0 * max(0.05, 1 - loss)
                resistance = r0 * (1 + 2.5 * loss)
                q_true = discharge_capacity(internal, resistance, current)
                q_meas = q_true + float(rng.normal(0, config.label_noise_ah))
                key = {"cell_id": cid, "week": week}
                data.rpt.append({**key, "discharge_capacity_ah": q_meas})
                data.truth.append(
                    {
                        **key,
                        "capacity_true_ah": q_true,
                        "internal_capacity_ah": internal,
                        "resistance_ohm": resistance,
                    }  # fmt: skip
                )
                t = np.arange(0, q_true / current * 3600, config.sample_interval_s)
                soc = 1 - current * t / 3600 / internal
                v = ocv(soc) - current * resistance
                temp = config.ambient_c + 40 * current**2 * resistance * (1 - np.exp(-t / 900))
                v = v + rng.normal(0, config.voltage_noise_v, t.size)
                i = -current + rng.normal(0, config.current_noise_a, t.size)
                temp = temp + rng.normal(0, config.temperature_noise_c, t.size)
                data.timeseries.extend(
                    {**key, "timestamp_s": a, "voltage_v": b, "current_a": d, "temperature_c": e}
                    for a, b, d, e in zip(
                        t.tolist(), v.tolist(), i.tolist(), temp.tolist(), strict=True
                    )
                )
    return data


def write(data: SynthData, out_dir: Path) -> Path:
    """Write CSVs plus manifest. Refuses to touch a directory that already has content."""
    if out_dir.exists() and any(out_dir.iterdir()):
        raise FileExistsError(f"{out_dir} is not empty; choose a new directory")
    out_dir.mkdir(parents=True, exist_ok=True)
    tables = {
        "cells": [c.model_dump() for c in data.cells],
        "conditions": data.conditions,
        "rpt": data.rpt,
        "truth_NOT_A_MODEL_INPUT": data.truth,
        "timeseries": data.timeseries,
    }
    for name, rows in tables.items():
        path = out_dir / f"{WATERMARK}_{name}.csv"
        with path.open("x", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, ["data_origin", *rows[0]], lineterminator="\n")
            w.writeheader()
            for row in rows:
                w.writerow(
                    {"data_origin": WATERMARK}
                    | {k: f"{v:.6g}" if isinstance(v, float) else v for k, v in row.items()}
                )
    return write_manifest(
        out_dir,
        experiment_id="SYN-v1",
        seed=data.config.seed,
        config=asdict(data.config),
        is_synthetic=True,
        limitations=[
            "Synthetic data with invented parameters; not evidence of real-world performance.",
            "Not real sensor-failure data: channels carry only small Gaussian noise.",
        ],
    )
