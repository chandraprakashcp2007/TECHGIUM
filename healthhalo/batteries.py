"""Battery configurations, and whether the models may be used on them."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field

from healthhalo.manifest import ROOT

CONFIG_FILE = ROOT / "config" / "batteries.yaml"


class Battery(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    id: str
    name: str
    chemistry: str
    format: str
    configuration: str
    rated_ah: float | None = Field(gt=0)
    voltage_v: tuple[float, float] | None
    status: Literal["validated", "not validated", "not supported"]
    source: str = Field(min_length=1)


class Scope(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    chemistry: str
    rated_ah: float
    c_rate: float


class Catalogue(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    model_scope: Scope
    batteries: tuple[Battery, ...]

    def get(self, ident: str) -> Battery:
        return next(b for b in self.batteries if b.id == ident)


def load(path: Path = CONFIG_FILE) -> Catalogue:
    return Catalogue.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))


def refusals(battery: Battery, scope: Scope) -> list[str]:
    """Why the models may not be used on this battery. Empty only for a validated configuration."""
    out = []
    if battery.chemistry != scope.chemistry:
        out.append(f"The models were trained on {scope.chemistry}, not {battery.chemistry}.")
    if battery.rated_ah != scope.rated_ah:
        size = "an unknown size" if battery.rated_ah is None else f"{battery.rated_ah:g} Ah"
        out.append(f"The models were trained on {scope.rated_ah:g} Ah cells, not {size}.")
    if battery.status != "validated":
        out.append("No accuracy test exists for this battery.")
    return out
