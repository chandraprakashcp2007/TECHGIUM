"""Dataset registry loader. A dataset is usable only once its entry says so."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

import yaml
from pydantic import Field, model_validator

from healthhalo.manifest import ROOT
from healthhalo.schema import Contract

REGISTRY = ROOT / "data" / "registry" / "datasets.yaml"
UNKNOWN = "UNKNOWN"


class Fact(Contract):
    """A claim about a dataset and where it was read. UNKNOWN carries no source."""

    value: str
    source: str | None = None

    @model_validator(mode="after")
    def _sourced(self):
        if (self.value == UNKNOWN) == bool(self.source):
            raise ValueError("a known value needs a source; UNKNOWN must not have one")
        return self


class DatasetEntry(Contract):
    id: str
    name: str
    landing_page: str
    proposed_role: str
    tier: Literal["A", "B", "C", "D"]
    download: Literal["none", "subset", "full"]
    loader: Literal["none", "planned", "tested"]
    approved_for_download: bool
    facts: dict[str, Fact]
    blockers: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def _complete(self):
        if missing := REQUIRED_FACTS - self.facts.keys():
            raise ValueError(f"{self.id}: missing facts {sorted(missing)}; use UNKNOWN")
        if self.download != "none" and not self.approved_for_download:
            raise ValueError(f"{self.id}: downloaded without approval")
        return self


REQUIRED_FACTS = {
    "doi", "license", "chemistry", "cell_model", "cell_count", "channels", "sampling",
    "conditions", "temperature", "capacity_label", "eol_definition", "access", "size",
}  # fmt: skip


def load(path: Path = REGISTRY) -> list[DatasetEntry]:
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    return [DatasetEntry.model_validate(d) for d in raw["datasets"]]
