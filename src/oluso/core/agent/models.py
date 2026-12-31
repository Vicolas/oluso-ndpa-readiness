"""What the Olùṣọ́ agent produces: the readiness report and its parts (brief Section 6.5).

Wording follows the brief (Section 4.1): "readiness", "self-assessment", "draft for
review"; never "audit", "certify" or "compliant".
"""

from __future__ import annotations

from datetime import date, datetime
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from oluso.core.classification.applicability import Severity
from oluso.core.classification.models import Classification

DISCLAIMER = (
    "Olùṣọ́ is readiness software, not a Data Protection Compliance Organisation (DPCO) "
    "and not legal advice. This is a self-assessment draft for review by a licensed DPCO "
    "or legal counsel."
)
LIMITS = (
    "This assessment is based on the organisation's declared practices and the structure "
    "of any data provided. It does not verify that records such as consents exist, or that "
    "data is accurate. Verification is part of the licensed DPCO's audit."
)


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Status(StrEnum):
    MET = "met"
    PARTIALLY_MET = "partially met"
    NOT_MET = "not met"
    UNKNOWN = "unknown"


class ObligationAssessment(_Frozen):
    obligation_id: str
    title: str
    severity: Severity
    applicability: Literal["applies", "may apply"]
    status: Status
    yes: int = 0  # evidence questions answered yes
    no: int = 0  # evidence questions answered no
    asked: int = 0  # evidence questions for this obligation
    reasoning: str  # why this status, in one sentence; no user content
    refs: tuple[str, ...]  # register ids
    citations: tuple[str, ...]  # canonical references, e.g. "NDPA s.39"

    @property
    def is_gap(self) -> bool:
        return self.status in (Status.NOT_MET, Status.PARTIALLY_MET)


class GapExplanation(_Frozen):
    obligation_id: str
    text: str
    citations: tuple[str, ...]
    source: Literal["model", "rules"]  # "rules": the register's own wording, no model
    removed_statements: tuple[str, ...] = ()  # removed by the figures or claims check
    flagged_citations: tuple[str, ...] = ()  # narrowed or removed by the citation check


class PlanItem(_Frozen):
    window: Literal["30 days", "60 days", "90 days"]
    obligation_id: str | None  # None for a filing deadline
    action: str
    severity: Severity | None
    due: date | None = None


MIN_COVERAGE = 70  # per cent of the applicable obligations, by severity weight


class ReadinessScore(_Frozen):
    value: int | None  # 0 to 100; None when too little could be assessed
    assessed: int
    unknown: int
    coverage: int  # per cent of the applicable obligations assessed, by severity weight
    withheld: str | None = None  # why no score is shown
    formula: str = (
        "Each assessed obligation counts by severity (high 3, medium 2, low 1) and status "
        "(met 1, partially met 0.5, not met 0). Score = 100 × weighted total ÷ highest "
        "possible total. Obligations whose status is unknown are left out and counted "
        "separately. No score is shown unless at least 70% of the applicable obligations, "
        "by severity weight, could be assessed, so leaving questions blank never earns a "
        "high score."
    )


class TraceStep(_Frozen):
    """One node's run, for the "How this was produced" panel. Counts only, never content."""

    node: str
    milliseconds: int
    summary: dict[str, int | str]


class ProviderUse(_Frozen):
    provider: str
    model: str
    data_left_machine: bool


class ReadinessReport(_Frozen):
    organisation_id: str
    organisation_name: str
    generated_at: datetime
    disclaimer: str = DISCLAIMER
    limits: str = LIMITS
    assessment_basis: str
    branding: str = "Olùṣọ́"
    classification: Classification
    car_due: date | None
    car_rule: str | None
    assessments: tuple[ObligationAssessment, ...]
    not_applicable: tuple[tuple[str, str], ...]  # (obligation id, the condition that failed)
    awaiting_review: tuple[str, ...]  # obligations whose sources are not yet confirmed
    explanations: tuple[GapExplanation, ...]
    plan: tuple[PlanItem, ...]
    score: ReadinessScore
    providers: tuple[ProviderUse, ...] = ()
    prompt_version: str | None = None
    trace: tuple[TraceStep, ...] = Field(default=())

    @property
    def gaps(self) -> list[ObligationAssessment]:
        return [a for a in self.assessments if a.is_gap]
