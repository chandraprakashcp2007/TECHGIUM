"""External test cell: CALCE CS2_8 (LCO/graphite, 1.1 Ah), for local evaluation only.

The publisher asks for citation and states no licence, so the files are never redistributed.
"""

from __future__ import annotations

import hashlib
import io
import json
import re
import urllib.request
import zipfile
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pandas as pd

from healthhalo.manifest import ROOT, sha256
from healthhalo.telemetry import WINDOW_V, Telemetry

RAW = ROOT / "data" / "raw" / "calce_cs2_8"
URL = "https://web.calce.umd.edu/batteries/data/CS2_8.zip"
SHA256 = "3abf380169cd4afc46c944dc6496f2784465333e710161701515da3d3033e9ae"
BYTES = 4_350_594
RATED_AH = 1.1


def fetch(out: Path = RAW) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    path = out / "CS2_8.zip"
    if not path.exists():
        request = urllib.request.Request(URL, headers={"User-Agent": "research-reader"})
        with urllib.request.urlopen(request, timeout=90) as r:
            body = r.read(BYTES + 1)
        if hashlib.sha256(body).hexdigest() != SHA256:
            raise RuntimeError("the published file has changed; nothing was saved")
        path.write_bytes(body)
    record = {
        "dataset": "CALCE CS2_8",
        "url": URL,
        "license": "none stated; the publisher asks for citation",
        "cite": "He, Williard, Osterman, Pecht, J. Power Sources 196(23), 10314-10321, 2011",
        "downloaded_at": datetime.now(UTC).isoformat(),
        "bytes_transferred": BYTES,
        "files": [{"file": path.name, "sha256": sha256(path)}],
    }
    source = out / "SOURCE.json"
    if not source.exists():
        source.write_text(json.dumps(record, indent=2), encoding="utf-8", newline="\n")
    return record


def _date(name: str) -> tuple[int, int, int]:
    match = re.search(r"_(\d+)_(\d+)_(\d+)\.txt$", name)
    if match is None:
        raise ValueError(f"unexpected log file name: {name}")
    m, d, y = map(int, match.groups())
    return y, m, d


def discharges(path: Path = RAW / "CS2_8.zip") -> tuple[list[tuple[str, float, Telemetry]], dict]:
    """(file date, capacity in Ah, telemetry) for each usable discharge, and exclusion counts.

    Log files are snapshots of a growing log, so a discharge can appear in several of them.
    """
    out, seen = [], set()
    dropped: Counter[str] = Counter()
    archive = zipfile.ZipFile(path)
    for name in sorted((n for n in archive.namelist() if n.endswith(".txt")), key=_date):
        d = pd.read_csv(io.BytesIO(archive.read(name)), sep="\t", usecols=range(15),
                        on_bad_lines="skip")  # fmt: skip
        d.columns = [c.strip() for c in d.columns]
        for c in ("Time", "mV", "mA"):
            d[c] = pd.to_numeric(d[c], errors="coerce")
        d = d.dropna(subset=["Time", "mV", "mA"])
        running = d["mA"] < -100
        for _, x in d[running].groupby((running != running.shift()).cumsum()):
            key = hashlib.sha256(x[["mV", "mA"]].to_numpy().tobytes()).digest()
            if key in seen:
                dropped["repeat of an earlier log"] += 1
                continue
            seen.add(key)
            tel = Telemetry(
                (x["Time"] - x["Time"].iloc[0]).to_numpy(float) * 60,
                x["mV"].to_numpy(float) / 1000,
                x["mA"].to_numpy(float) / 1000,
            )
            if len(x) < 20 or tel.v[-1] > 3.2:
                dropped["not a full discharge"] += 1
            elif abs(np.median(tel.i) / -(RATED_AH / 2) - 1) > 0.05:
                dropped["not at C/2"] += 1
            elif tel.v[0] <= WINDOW_V[0]:
                dropped["first sample already below 4.0 V"] += 1
            else:
                amps = -tel.i
                ah = float(np.sum((amps[1:] + amps[:-1]) / 2 * np.diff(tel.t)) / 3600)
                out.append(("20{:02d}-{:02d}-{:02d}".format(*_date(name)), ah, tel))
    return out, dict(dropped)
