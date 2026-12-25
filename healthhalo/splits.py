"""Condition-level splits. Rows, and cells sharing a test condition, never straddle a split."""

from __future__ import annotations

import random
from collections.abc import Iterable, Mapping

from healthhalo.schema import CellMeta, Contract


class LeakageError(ValueError):
    """A cell or test condition appears in more than one split."""


class SplitManifest(Contract):
    seed: int | None
    splits: dict[str, tuple[str, ...]]  # split name -> cell ids


def check_split(manifest: SplitManifest, cells: Iterable[CellMeta]) -> None:
    cells = list(cells)
    by_id = {c.cell_id: c for c in cells}
    if len(by_id) != len(cells):
        raise ValueError("duplicate cell_id in metadata")
    cell_split: dict[str, str] = {}
    condition_split: dict[tuple[str, str], str] = {}
    for name, ids in manifest.splits.items():
        if not ids:
            raise ValueError(f"split {name!r} is empty")
        for cid in ids:
            if cid not in by_id:
                raise ValueError(f"unknown cell {cid!r}")
            if cid in cell_split:
                raise LeakageError(f"cell {cid!r} is in {cell_split[cid]!r} and {name!r}")
            cell_split[cid] = name
            key = (by_id[cid].dataset_id, by_id[cid].condition_id)
            if condition_split.setdefault(key, name) != name:
                raise LeakageError(f"condition {key} is in {condition_split[key]!r} and {name!r}")
    if missing := by_id.keys() - cell_split.keys():
        raise ValueError(f"cells not assigned to any split: {sorted(missing)}")
    for field in ("chemistry", "is_synthetic"):
        if len({getattr(c, field) for c in cells}) > 1:
            raise ValueError(f"cells mix {field} values; split them separately (rules R03, R18)")


def split_by_condition(
    cells: Iterable[CellMeta], fractions: Mapping[str, float], seed: int
) -> SplitManifest:
    cells = list(cells)
    if abs(sum(fractions.values()) - 1) > 1e-9 or min(fractions.values()) <= 0:
        raise ValueError("fractions must be positive and sum to 1")
    groups: dict[tuple[str, str], list[str]] = {}
    for c in cells:
        groups.setdefault((c.dataset_id, c.condition_id), []).append(c.cell_id)
    keys = sorted(groups)
    random.Random(seed).shuffle(keys)
    splits, start, cumulative = {}, 0, 0.0
    for name, fraction in fractions.items():
        cumulative += fraction
        end = round(cumulative * len(keys))
        splits[name] = tuple(sorted(cid for k in keys[start:end] for cid in groups[k]))
        start = end
    manifest = SplitManifest(seed=seed, splits=splits)
    check_split(manifest, cells)
    return manifest
