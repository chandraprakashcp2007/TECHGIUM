"""Download complete records for a few ISU-ILCC cells, under a hard byte limit.

The publisher offers one 929 MB archive. HTTP byte ranges let us read its index and then only the
selected members, so each chosen cell is complete and nothing else is transferred.
"""

from __future__ import annotations

import io
import json
import random
import re
import time
import urllib.request
import zipfile
from datetime import UTC, datetime
from http.client import IncompleteRead
from pathlib import Path
from urllib.error import URLError

from healthhalo.manifest import sha256

BUDGET_BYTES = 95_000_000  # owner's limit is 100 MB for the whole step
ARCHIVE_URL = "https://ndownloader.figshare.com/files/43756491"
ARCHIVE_MD5 = "36331bf80f21d00e19a9a45095f542e8"  # published; covers the full archive only
DOI = "10.25380/iastate.22582234.v2"
MEMBER = re.compile(r"RPT_json/Release \d\.0/(G(\d+)C\d+)\.json$")


class BudgetExceeded(RuntimeError):
    pass


class RangeFile(io.RawIOBase):
    """Read-only remote file that counts every byte and refuses to pass the budget."""

    def __init__(self, url: str, budget: int):
        self.url, self.budget, self.used, self.pos = url, budget, 0, 0
        self.size = 1
        self._get(0, 0)

    def _open(self, start: int, end: int):
        request = urllib.request.Request(
            self.url, headers={"Range": f"bytes={start}-{end}", "User-Agent": "research-reader"}
        )
        response = urllib.request.urlopen(request, timeout=60)
        if response.status != 206:
            response.close()
            raise RuntimeError("server ignored the byte range; refusing a full download")
        self.size = int(response.headers["Content-Range"].rsplit("/", 1)[1])
        return response

    def _get(self, start: int, end: int) -> bytes:
        """Every attempt is charged in full, so retries cannot pass the budget."""
        for attempt in range(4):
            n = end - start + 1
            if self.used + n > self.budget:
                raise BudgetExceeded(f"{self.used + n} bytes would exceed {self.budget}")
            try:
                with self._open(start, end) as r:
                    self.used += n
                    return r.read()
            except (URLError, ConnectionError, TimeoutError, IncompleteRead):
                if attempt == 3:
                    raise
                time.sleep(2**attempt)
        raise AssertionError("unreachable")

    def readable(self):
        return True

    def seekable(self):
        return True

    def tell(self):
        return self.pos

    def seek(self, offset, whence=0):
        self.pos = {0: 0, 1: self.pos, 2: self.size}[whence] + offset
        return self.pos

    def readinto(self, buffer):
        n = min(len(buffer), self.size - self.pos)
        if n <= 0:
            return 0
        data = self._get(self.pos, self.pos + n - 1)
        buffer[: len(data)] = data
        self.pos += len(data)
        return len(data)


def select(members: list[zipfile.ZipInfo], n_conditions: int, seed: int) -> list[zipfile.ZipInfo]:
    """One random cell from each of n random conditions. File size plays no part."""
    groups: dict[int, list[zipfile.ZipInfo]] = {}
    for m in sorted(members, key=lambda m: m.filename):
        if match := MEMBER.search(m.filename):
            groups.setdefault(int(match[2]), []).append(m)
    rng = random.Random(seed)
    return [rng.choice(groups[g]) for g in rng.sample(sorted(groups), n_conditions)]


def cell_name(member: str) -> str:
    match = MEMBER.search(member)
    if match is None:
        raise ValueError(f"unexpected file name in the archive: {member}")
    return match[1]


def fetch(out: Path, n_conditions: int, seed: int, dry_run: bool) -> dict:
    remote = RangeFile(ARCHIVE_URL, BUDGET_BYTES)
    archive = zipfile.ZipFile(io.BufferedReader(remote, 1 << 16))
    chosen = select(archive.infolist(), n_conditions, seed)
    planned = sum(m.compress_size for m in chosen)
    summary = {
        "cells": [cell_name(m.filename) for m in chosen],
        "planned_bytes": planned,
        "budget_bytes": BUDGET_BYTES,
    }
    if planned + remote.used + 200_000 > BUDGET_BYTES:
        raise BudgetExceeded(f"selection needs {planned} bytes; choose fewer conditions")
    if dry_run:
        return summary
    out.mkdir(parents=True, exist_ok=False)
    files = []
    for m in chosen:
        name = cell_name(m.filename) + ".json"
        body = archive.read(m)  # raises BadZipFile if the CRC-32 does not match
        (out / name).write_bytes(body)
        files.append(
            {
                "file": name,
                "archive_member": m.filename,
                "compressed_bytes": m.compress_size,
                "bytes": m.file_size,
                "crc32": f"{m.CRC:08x}",
                "sha256": sha256(out / name),
            }  # fmt: skip
        )
    record = summary | {
        "dataset": "ISU-ILCC",
        "doi": DOI,
        "license": "CC BY 4.0",
        "url": ARCHIVE_URL,
        "archive_md5_published": ARCHIVE_MD5,
        "archive_md5_verified": False,
        "downloaded_at": datetime.now(UTC).isoformat(),
        "bytes_transferred": remote.used,
        "sampling": f"seed {seed}: {n_conditions} random conditions, one random cell from each",
        "files": files,
        "limitations": [
            "Subset of 251 cells; one cell per condition, so within-condition spread is unknown.",
            "Only the CRC-32 of each member is verified; the archive MD5 needs the full file.",
        ],
    }
    (out / "SOURCE.json").write_text(json.dumps(record, indent=2), encoding="utf-8", newline="\n")
    with (out / "ATTRIBUTION.txt").open("w", encoding="utf-8", newline="\n") as f:
        f.write(
            "ISU-ILCC Battery Aging Dataset, Li, Liu, Thelen, Tischer and Hu.\n"
            f"https://doi.org/{DOI} - CC BY 4.0 - unmodified files, subset of cells.\n"
        )
    return record
