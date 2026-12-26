"""Run manifests: what ran, on what, with what. Every experiment writes one (rule R13)."""

from __future__ import annotations

import hashlib
import json
import platform
import subprocess
import uuid
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import healthhalo

ROOT = Path(__file__).resolve().parent.parent


def sha256(path: Path) -> str:
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def _git(*args: str) -> str | None:
    try:
        r = subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, text=True)
    except FileNotFoundError:
        return None
    return r.stdout.strip() if r.returncode == 0 else None


def write_manifest(
    out_dir: Path,
    *,
    experiment_id: str,
    seed: int,
    config: dict[str, Any],
    is_synthetic: bool,
    limitations: list[str],
    inputs: Sequence[Path] = (),
) -> Path:
    """Hash everything already in out_dir and record it. Call last; never overwrites."""
    status = _git("status", "--porcelain")
    lock = ROOT / "uv.lock"
    record = {
        "run_id": f"{experiment_id}-{datetime.now(UTC):%Y%m%dT%H%M%SZ}-{uuid.uuid4().hex[:6]}",
        "experiment_id": experiment_id,
        "created_at": datetime.now(UTC).isoformat(),
        "is_synthetic": is_synthetic,
        "seed": seed,
        "config": config,
        "code": {
            "version": healthhalo.__version__,
            "git_commit": _git("rev-parse", "--verify", "HEAD"),  # null before first commit
            "git_dirty": None if status is None else bool(status),
        },
        "environment": {
            "python": platform.python_version(),
            "platform": f"{platform.system()}-{platform.machine()}",
            "uv_lock_sha256": sha256(lock) if lock.exists() else None,
        },
        "inputs": {p.name: sha256(p) for p in inputs},
        "outputs": {
            p.relative_to(out_dir).as_posix(): sha256(p)
            for p in sorted(out_dir.rglob("*"))
            if p.is_file()
        },
        "limitations": limitations,
    }
    path = out_dir / "manifest.json"
    with path.open("x", encoding="utf-8", newline="\n") as f:
        json.dump(record, f, indent=2)
    return path
