"""ISU-ILCC reference tests: raw JSON to validated records.

Channels follow the publisher's README: Q, V, I, E and timestamps. There is no temperature.
The recorded Q channel is not used, because it comes from the same current sensor as I.
"""

from __future__ import annotations

import json
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from healthhalo.manifest import ROOT, sha256
from healthhalo.schema import CellMeta, LabelDefinition
from healthhalo.telemetry import WINDOW_V, Telemetry

RAW = ROOT / "data" / "raw" / "isu_ilcc_rpt"
PROCESSED = ROOT / "data" / "processed" / "isu_ilcc_rpt"
RATED_AH = 0.25
C2_CURRENT_A = -0.125
CROP_BELOW_V = 0.06  # keep this much voltage below the window, drop the rest of the discharge
MAX_DUPLICATE_STAMPS = 0.05
LABEL = LabelDefinition(
    reference="rated",
    eol_fraction=0.8,
    measurement="C/5 discharge capacity from the reference performance test",
    source="arXiv 2307.08382 and README_V2.0.pdf section 3.4",
)


@dataclass(frozen=True)
class Record:
    cell_id: str
    condition_id: str
    rpt: int
    days: float
    soh: float  # measured C/5 capacity over rated capacity
    quarantine: str  # empty when usable for fitting
    telemetry: Telemetry


def parse_cell(path: Path) -> list[Record]:
    data = json.loads(json.loads(path.read_text(encoding="utf-8")))  # published double-encoded
    trace, label = data["QV_discharge_C_2"], data["capacity_discharge_C_5"]
    starts = data["start_stop_time"]["start"]
    lengths = {len(label), len(starts), *(len(trace[k]) for k in ("t", "V", "I"))}
    if len(lengths) != 1:
        raise ValueError(f"{path.name}: inconsistent number of reference tests {lengths}")
    cell = path.stem
    records, first = [], None
    for k, capacity in enumerate(label):
        if isinstance(capacity, list) or not trace["V"][k]:
            continue  # the publisher marks a skipped test with an empty list
        begin = np.datetime64(starts[k])
        first = begin if first is None else first
        stamps = np.array(trace["t"][k], "datetime64[ms]").astype(float) / 1000
        t = stamps - stamps[0]
        v, i = np.array(trace["V"][k], float), np.array(trace["I"][k], float)
        below = np.flatnonzero(v < WINDOW_V[1] - CROP_BELOW_V)
        end = below[0] + 1 if below.size else len(v)
        tel = Telemetry(t[:end], v[:end], i[:end])
        duplicates = float(np.mean(np.diff(tel.t) <= 0))
        problem = ""
        if duplicates > MAX_DUPLICATE_STAMPS:
            problem = f"{duplicates:.0%} of timestamps do not advance"
        elif not np.isfinite([*v, *i]).all() or not (0 < capacity < 2 * RATED_AH):
            problem = "missing or impossible values"
        records.append(
            Record(
                cell,
                cell.split("C")[0],
                k,
                float((begin - first) / np.timedelta64(1, "D")),
                capacity / RATED_AH,
                problem,
                tel,
            )  # fmt: skip
        )
    return records


def prepare(raw: Path = RAW, out: Path = PROCESSED) -> pd.DataFrame:
    """Verify raw hashes, parse every cell, and cache a compact form."""
    source = json.loads((raw / "SOURCE.json").read_text(encoding="utf-8"))
    paths = []
    for f in source["files"]:
        if sha256(raw / f["file"]) != f["sha256"]:
            raise ValueError(f"{f['file']} has changed since download")
        paths.append(raw / f["file"])
    with ProcessPoolExecutor(max_workers=4) as pool:
        records = [r for cell in pool.map(parse_cell, sorted(paths)) for r in cell]
    out.mkdir(parents=True, exist_ok=True)
    table = pd.DataFrame(
        [
            {
                k: getattr(r, k)
                for k in ("cell_id", "condition_id", "rpt", "days", "soh", "quarantine")
            }
            | {"samples": len(r.telemetry.t)}
            for r in records
        ]  # fmt: skip
    )
    table.to_csv(out / "records.csv", index=False, lineterminator="\n")
    np.savez_compressed(
        out / "telemetry.npz",
        t=np.concatenate([r.telemetry.t for r in records]),
        v=np.concatenate([r.telemetry.v for r in records]),
        i=np.concatenate([r.telemetry.i for r in records]),
    )
    return table


def load(path: Path = PROCESSED) -> list[Record]:
    if not (path / "records.csv").exists():
        raise FileNotFoundError("no prepared data; run `python -m healthhalo prepare`")
    table = pd.read_csv(path / "records.csv", keep_default_na=False)
    with np.load(path / "telemetry.npz") as z:
        t, v, i = z["t"], z["v"], z["i"]
    ends = np.cumsum(table["samples"])
    return [
        Record(r.cell_id, r.condition_id, int(r.rpt), float(r.days), float(r.soh), r.quarantine,
               Telemetry(t[e - r.samples : e], v[e - r.samples : e], i[e - r.samples : e]))
        for r, e in zip(table.itertuples(), ends, strict=True)
    ]  # fmt: skip


def cell_metadata(records: list[Record]) -> list[CellMeta]:
    return [
        CellMeta(cell_id=c, dataset_id="ISU-ILCC", is_synthetic=False, chemistry="NMC/graphite",
                 condition_id=g, rated_capacity_ah=RATED_AH, license_id="CC BY 4.0",
                 source_url="https://doi.org/10.25380/iastate.22582234.v2")
        for c, g in sorted({(r.cell_id, r.condition_id) for r in records})
    ]  # fmt: skip
