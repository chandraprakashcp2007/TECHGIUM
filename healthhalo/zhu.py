"""External test cells: Zhu et al., NCM 18650 cycling data (Zenodo 6379166, CC BY 4.0)."""

from __future__ import annotations

import io
import json
import random
import zipfile
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pandas as pd

from healthhalo.fetch import RangeFile
from healthhalo.manifest import ROOT, sha256
from healthhalo.telemetry import WINDOW_V, Telemetry

RAW = ROOT / "data" / "raw" / "zhu_ncm_subset"
URL = "https://zenodo.org/api/records/6379166/files/Dataset_2_NCM_battery.zip/content"
BUDGET_BYTES = 12_500_000
MAX_MEMBER = 6_000_000
RATED_AH = 3.5


def fetch(out: Path = RAW, seed: int = 20261225) -> dict:
    """One random 25 C cell and one random 45 C cell, chosen before looking at any content."""
    remote = RangeFile(URL, BUDGET_BYTES)
    archive = zipfile.ZipFile(io.BufferedReader(remote, 1 << 16))
    rng = random.Random(seed)
    out.mkdir(parents=True, exist_ok=False)
    files = []
    for group in ("CY25-", "CY45-"):
        options = sorted(
            (m for m in archive.infolist()
             if m.filename.split("/")[-1].startswith(group) and m.compress_size < MAX_MEMBER),
            key=lambda m: m.filename,
        )  # fmt: skip
        m = rng.choice(options)
        name = m.filename.split("/")[-1].replace("#", "")
        (out / name).write_bytes(archive.read(m))
        files.append({"file": name, "archive_member": m.filename, "bytes": m.file_size,
                      "compressed_bytes": m.compress_size, "options": len(options),
                      "sha256": sha256(out / name)})  # fmt: skip
    record = {
        "dataset": "Zhu et al. 2022, NCM 18650 cycling",
        "doi": "10.5281/zenodo.6379166",
        "license": "CC BY 4.0",
        "url": URL,
        "downloaded_at": datetime.now(UTC).isoformat(),
        "bytes_transferred": remote.used,
        "sampling": f"seed {seed}: one random cell per temperature, compressed size under 6 MB",
        "files": files,
    }
    (out / "SOURCE.json").write_text(json.dumps(record, indent=2), encoding="utf-8", newline="\n")
    return record


def discharges(path: Path) -> list[tuple[int, float, Telemetry]]:
    """(cycle, capacity in Ah, telemetry) for every discharge that covers the input window."""
    d = pd.read_csv(path)
    d.columns = [c.strip().strip("'") for c in d.columns]
    out = []
    for cycle, c in d.groupby("cycle number"):
        run = c[c["<I>/mA"] < -0.1 * RATED_AH * 1000]
        if len(run) < 10:
            continue
        t = run["time/s"].to_numpy(float)
        tel = Telemetry(
            t - t[0], run["Ecell/V"].to_numpy(float), run["<I>/mA"].to_numpy(float) / 1000
        )
        if tel.v[0] <= WINDOW_V[0] or tel.v[-1] >= WINDOW_V[1]:
            continue
        amps = -tel.i
        capacity = float(np.sum((amps[1:] + amps[:-1]) / 2 * np.diff(tel.t)) / 3600)
        out.append((int(cycle), capacity, tel))
    return out
