"""Reliability gate: turns a prediction plus data quality into NORMAL, WARNING or ABSTAIN."""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum

from pydantic import Field

from healthhalo.quality import CHECKS, Finding
from healthhalo.schema import Contract, Estimate, HealthAssessment, Provenance, Status


class GateConfig(Contract):
    nominal_coverage: float = Field(0.90, gt=0, lt=1)
    max_half_width: float = Field(0.15, gt=0)
    warn_margin: float = Field(1.5, ge=1)
    abstain_ratio: float = Field(3.0, ge=1)
    missing_abstain: float = Field(0.20, gt=0, le=1)
    use_width: bool = True
    use_quality: bool = True
    use_current_reference: bool = False


class Decision(StrEnum):
    NORMAL = "NORMAL"
    WARNING = "WARNING"
    ABSTAIN = "ABSTAIN"


class Grade(StrEnum):
    A = "A"
    B = "B"
    C = "C"
    D = "D"


GRADE_MEANING = {
    Grade.A: "All checks pass and the model is validated on an independent dataset.",
    Grade.B: "All checks pass. The model is validated only on held-out cells of one dataset.",
    Grade.C: "At least one check exceeded its clean limit. An estimate is given with a warning.",
    Grade.D: "No reliable estimate. The evidence does not support a number.",
}
STATUS = {
    Decision.NORMAL: Status.ISSUED,
    Decision.WARNING: Status.LIMITED,
    Decision.ABSTAIN: Status.ABSTAINED,
}


@dataclass(frozen=True)
class Verdict:
    decision: Decision
    grade: Grade
    reasons: tuple[str, ...]


def decide(
    *,
    in_scope: bool,
    window_covered: bool,
    half_width: float,
    findings: list[Finding],
    config: GateConfig,
    externally_validated: bool = False,
) -> Verdict:
    stop: list[str] = []
    warn: list[str] = []
    if not in_scope:
        stop.append("The signal does not come from a validated battery test.")
    elif not window_covered:
        stop.append("The recording does not cover the required 4.0 V to 3.6 V window.")
    elif not math.isfinite(half_width):
        stop.append("There is too little calibration data for an interval.")
    elif config.use_width and half_width > config.max_half_width:
        stop.append("The prediction interval is wider than the configured limit.")
    if config.use_quality:
        for f in findings:
            text = f"{CHECKS[f.check].label}: {CHECKS[f.check].explains}"
            (stop if f.severity == "ABSTAIN" else warn).append(text)
    if stop:
        return Verdict(Decision.ABSTAIN, Grade.D, tuple(stop + warn))
    if warn:
        return Verdict(Decision.WARNING, Grade.C, tuple(warn))
    return Verdict(Decision.NORMAL, Grade.A if externally_validated else Grade.B, ())


def to_assessment(
    verdict: Verdict,
    *,
    battery_id: str,
    value: float | None,
    half_width: float | None,
    coverage: float,
    provenance: dict[str, str],
) -> HealthAssessment:
    """Build the only object channels may read. An abstention drops the number here."""
    estimates: tuple[Estimate, ...] = ()
    if verdict.decision is not Decision.ABSTAIN:
        if value is None or half_width is None:
            raise ValueError("an accepted estimate needs a value and an interval")
        estimates = (
            Estimate(
                quantity="SOH",
                unit="fraction of rated capacity",
                value=value,
                lower=value - half_width,
                upper=value + half_width,
                nominal_coverage=coverage,
                interval_semantics=(
                    "Average coverage for clean records from new cells like the calibration cells. "
                    "Not a guarantee for this battery, and not valid for corrupted input."
                ),
            ),
        )
    return HealthAssessment(
        battery_id=battery_id,
        status=STATUS[verdict.decision],
        estimates=estimates,
        reasons=verdict.reasons,
        provenance=Provenance(issued_at=datetime.now(UTC), **provenance),
    )
