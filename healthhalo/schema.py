"""Typed data contracts. See docs/architecture.md and docs/abstention-policy.md."""

from __future__ import annotations

from enum import StrEnum
from typing import Literal, Self

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

SYNTHETIC_PREFIX = "SYN-"


class Contract(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)


class CellMeta(Contract):
    cell_id: str
    dataset_id: str
    is_synthetic: bool
    chemistry: str
    condition_id: str  # cells sharing a test condition are not independent
    rated_capacity_ah: float = Field(gt=0)
    source_url: str | None = None
    license_id: str | None = None

    @model_validator(mode="after")
    def _synthetic_is_labelled(self) -> Self:
        for name in ("cell_id", "dataset_id"):
            if getattr(self, name).startswith(SYNTHETIC_PREFIX) != self.is_synthetic:
                raise ValueError(f"{name} must start with {SYNTHETIC_PREFIX!r} iff is_synthetic")
        if not self.is_synthetic and not (self.source_url and self.license_id):
            raise ValueError("real data requires source_url and license_id")
        return self


class LabelDefinition(Contract):
    """What SOH and EOL mean in one experiment. No field has a default (rule R02)."""

    reference: Literal["rated", "initial"]
    eol_fraction: float = Field(gt=0, lt=1)
    measurement: str = Field(min_length=1)
    source: str = Field(min_length=1)


class RulLabel(Contract):
    """Time from `at` to EOL. If censored, the true value is only known to exceed `value`."""

    at: float
    value: float = Field(ge=0)
    censored: bool


def rul_labels(times: list[float], soh: list[float], definition: LabelDefinition) -> list[RulLabel]:
    """First measured crossing of the EOL threshold; right-censored if never crossed.

    Times at or after the crossing get no label. The crossing is not interpolated, so
    resolution is limited to the measurement interval.
    """
    if len(times) != len(soh) or not times:
        raise ValueError("times and soh must be non-empty and of equal length")
    if any(b <= a for a, b in zip(times, times[1:], strict=False)):
        raise ValueError("times must be strictly increasing")
    eol = next((t for t, s in zip(times, soh, strict=True) if s <= definition.eol_fraction), None)
    end = times[-1] if eol is None else eol
    return [
        RulLabel(at=t, value=end - t, censored=eol is None) for t in times if eol is None or t < eol
    ]


class Status(StrEnum):
    ISSUED = "ISSUED"
    LIMITED = "LIMITED"
    ABSTAINED = "ABSTAINED"
    REJECTED_INTEGRITY = "REJECTED_INTEGRITY"
    EXPIRED = "EXPIRED"
    REVOKED = "REVOKED"


class Provenance(Contract):
    method: str = Field(min_length=1)
    method_version: str = Field(min_length=1)
    dataset_id: str = Field(min_length=1)
    run_id: str = Field(min_length=1)
    issued_at: AwareDatetime


class Estimate(Contract):
    quantity: Literal["SOH", "RUL"]
    unit: str = Field(min_length=1)
    value: float
    lower: float
    upper: float
    nominal_coverage: float = Field(gt=0, lt=1)
    interval_semantics: str = Field(min_length=1)  # what the interval claims, for whom

    @model_validator(mode="after")
    def _ordered(self) -> Self:
        if not self.lower <= self.value <= self.upper:
            raise ValueError("require lower <= value <= upper")
        return self


class HealthAssessment(Contract):
    """The only object a user-facing channel may read.

    A rejected prediction is not flagged here, it is absent: any status other than ISSUED or
    LIMITED cannot carry an estimate, so a channel has no number to leak.
    """

    battery_id: str
    status: Status
    estimates: tuple[Estimate, ...] = ()
    reasons: tuple[str, ...] = ()
    provenance: Provenance

    @model_validator(mode="after")
    def _gate(self) -> Self:
        if self.status in (Status.ISSUED, Status.LIMITED):
            if not self.estimates:
                raise ValueError(f"{self.status} requires at least one estimate")
        elif self.estimates:
            raise ValueError(f"{self.status} must not carry a health number")
        if self.status is not Status.ISSUED and not self.reasons:
            raise ValueError(f"{self.status} requires a reason")
        return self
