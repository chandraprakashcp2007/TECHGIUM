"""Contract for a FUTURE assistant. No language model is connected. See docs/assistant.md."""

from __future__ import annotations

import re
from typing import Literal

from pydantic import Field

from healthhalo.schema import Contract, HealthAssessment, Status


class Fact(Contract):
    """A number the assistant may state, produced by deterministic code."""

    id: str = Field(pattern=r"^[a-z0-9_.-]{1,64}$")
    text: str = Field(min_length=1)  # exact display form, unit included, e.g. "91.2 % of rated"
    source: str = Field(min_length=1)  # run ID or assessment field


class Passage(Contract):
    """One retrieved piece of project documentation."""

    id: str = Field(pattern=r"^[a-z0-9_.-]{1,64}$")
    document: str
    section: str
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    text: str


class AssistantRequest(Contract):
    question: str = Field(min_length=1, max_length=2000)
    language: Literal["en", "ta", "hi"] = "en"
    assessment: HealthAssessment
    facts: tuple[Fact, ...] = ()
    passages: tuple[Passage, ...] = ()


class AssistantResponse(Contract):
    """`text` refers to numbers only as {fact:id}; the application fills in the display form."""

    text: str = Field(min_length=1)
    cited_passages: tuple[str, ...] = ()
    status: Status


class PolicyViolation(ValueError):
    pass


_SLOT = re.compile(r"\{fact:([a-z0-9_.-]{1,64})\}")
_NUMBER_WORD = re.compile(
    r"\b(two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|\w+teen|twenty|thirty|forty|"
    r"fifty|sixty|seventy|eighty|ninety|hundred|half|quarter|percent)\b",
    re.IGNORECASE,
)
_NO_ESTIMATE = "No reliable estimate is available."


def assessment_facts(a: HealthAssessment) -> tuple[Fact, ...]:
    """Facts from an assessment. An abstention has none, so nothing can be quoted."""
    out = []
    for e in a.estimates:
        key, source = e.quantity.lower(), f"assessment {a.provenance.run_id}"
        for name in ("value", "lower", "upper"):
            out.append(
                Fact(id=f"{key}.{name}", text=f"{getattr(e, name):.1%} of rated", source=source)
            )
    return tuple(out)


def render(request: AssistantRequest, response: AssistantResponse) -> str:
    """Check a draft against the numeric policy and fill in the facts, or raise."""
    if response.status != request.assessment.status:
        raise PolicyViolation("the draft changes the assessment status")
    if unknown := set(response.cited_passages) - {p.id for p in request.passages}:
        raise PolicyViolation(f"unknown passages cited: {sorted(unknown)}")
    facts = {f.id: f.text for f in (*assessment_facts(request.assessment), *request.facts)}
    prose = _SLOT.sub("", response.text)
    if any(c.isnumeric() for c in prose) or _NUMBER_WORD.search(prose):
        raise PolicyViolation("the draft writes a number directly instead of citing a fact")
    if missing := {m for m in _SLOT.findall(response.text) if m not in facts}:
        raise PolicyViolation(f"unknown facts cited: {sorted(missing)}")
    text = _SLOT.sub(lambda m: facts[m[1]], response.text)
    if request.assessment.estimates or text.startswith(_NO_ESTIMATE):
        return text
    return f"{_NO_ESTIMATE} {text}"
