"""The Olùṣọ́ agent's steps as plain functions (brief Section 6.5).

Each step is small and testable on its own; ``services/agent.py`` wires them into a
LangGraph graph and records the trace. Only two steps can use a model: Intake (to read
an optional free-text description) and Explain (to write each gap's explanation). Both
work without one: Intake keeps the structured answers as they are, and Explain falls back
to the obligation's own wording from the register. So the agent always finishes, and the
showcase can be computed with no model at all.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import date

from pydantic import BaseModel, ConfigDict, Field

from oluso.core.agent.models import (
    MIN_COVERAGE,
    GapExplanation,
    ObligationAssessment,
    PlanItem,
    ReadinessScore,
    Status,
)
from oluso.core.citations.forms import bracket_citations
from oluso.core.citations.negatives import check_negative_claims
from oluso.core.citations.resolve import CorpusIndex
from oluso.core.citations.support import check_figures
from oluso.core.citations.typography import plain
from oluso.core.citations.validator import refs_in_brackets, validate_citations
from oluso.core.classification.applicability import (
    Applicability,
    ProfileFacts,
    Severity,
    applicable_obligations,
)
from oluso.core.classification.models import Classification, RegistrationFacts
from oluso.core.classification.rules import classify
from oluso.core.knowledge.references import ReferenceRegister
from oluso.core.llm.errors import ProviderError
from oluso.core.llm.router import ProviderRouter
from oluso.core.models import Chunk, Message
from oluso.core.organisation import EvidenceAnswer, OrganisationProfile
from oluso.core.privacy.redaction import redact
from oluso.core.retrieval.models import unit_label

SEVERITY_WEIGHT = {Severity.HIGH: 3, Severity.MEDIUM: 2, Severity.LOW: 1}
STATUS_CREDIT = {Status.MET: 1.0, Status.PARTIALLY_MET: 0.5, Status.NOT_MET: 0.0}


# ----------------------------------------------------------------------------- 1 Intake


class IntakeFacts(BaseModel):
    """What the model may read from a free-text description: yes/no facts and counts only."""

    model_config = ConfigDict(extra="forbid")

    staff_count: int | None = Field(default=None, ge=0)
    data_subjects_6_months: int | None = Field(default=None, ge=0)
    has_website: bool | None = None
    uses_cookies: bool | None = None
    uses_processors: bool | None = None
    transfers_abroad: bool | None = None
    processes_children_data: bool | None = None
    processes_sensitive_data: bool | None = None
    high_risk_processing: bool | None = None


class IntakeResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    profile: OrganisationProfile
    filled: tuple[str, ...] = ()  # facts the description supplied (names only)
    provider: str | None = None
    model: str | None = None
    data_left_machine: bool = False


def intake(
    profile: OrganisationProfile,
    description: str | None,
    router: ProviderRouter | None,
    prompt: str,
) -> IntakeResult:
    """Fill facts the profile leaves unknown from a free-text description.

    The description is redacted before any model sees it, and only facts that are still
    unknown are filled: a structured answer always wins over the model's reading.
    """
    if not description or not description.strip() or router is None:
        return IntakeResult(profile=profile)
    redacted = redact(description).text
    messages = [
        Message(role="system", content=prompt),
        Message(role="user", content=f"<description>{redacted}</description>"),
    ]
    try:
        found, result = router.generate_structured(messages, IntakeFacts)
    except ProviderError:
        return IntakeResult(profile=profile)

    registration = profile.registration.model_dump()
    practices = profile.practices.model_dump()
    filled: list[str] = []
    for name, value in found.model_dump().items():
        if value is None:
            continue
        target = registration if name in registration else practices
        if name in target and target[name] is None:
            target[name] = value
            filled.append(name)
    updated = profile.model_copy(
        update={
            "registration": RegistrationFacts(**registration),
            "practices": ProfileFacts(**practices),
        }
    )
    return IntakeResult(
        profile=updated,
        filled=tuple(filled),
        provider=result.provider,
        model=result.model,
        data_left_machine=result.data_leaves_machine,
    )


# --------------------------------------------------------------- 2 Classify, 3 Applicability


def classify_step(profile: OrganisationProfile, register: ReferenceRegister) -> Classification:
    return classify(profile.registration, register=register)


def applicability_step(
    classification: Classification, profile: OrganisationProfile, register: ReferenceRegister
) -> Applicability:
    return applicable_obligations(classification, profile.practices, register=register)


# ----------------------------------------------------------------------------- 4 Assess


def _status(answers: Sequence[EvidenceAnswer]) -> tuple[Status, int, int]:
    yes = sum(1 for a in answers if a.answer == "yes")
    no = sum(1 for a in answers if a.answer == "no")
    if not answers:
        return Status.UNKNOWN, 0, 0
    if no == 0:
        return Status.MET, yes, no
    if yes == 0:
        return Status.NOT_MET, yes, no
    return Status.PARTIALLY_MET, yes, no


def assess(
    applicability: Applicability,
    evidence: Mapping[str, Sequence[EvidenceAnswer]],
    register: ReferenceRegister,
) -> list[ObligationAssessment]:
    """Compare the evidence answers with each obligation that applies or may apply.

    Rule-based: every answer here is an explicit yes or no, so no model is needed. All
    yes is met, all no is not met, a mix is partially met, and no answers is unknown.
    """
    out = []
    for item in applicability.applicable:
        obligation = item.obligation
        answers = evidence.get(obligation.id, ())
        status, yes, no = _status(answers)
        if status is Status.UNKNOWN:
            reasoning = "No answers were given to this obligation's evidence questions."
        else:
            reasoning = (
                f"{yes} of {len(obligation.evidence_questions)} evidence questions answered yes"
                f" and {no} answered no."
            )
        if item.status == "may apply":
            reasoning += " It may apply: " + ", ".join(item.unknown) + " is not known."
        out.append(
            ObligationAssessment(
                obligation_id=obligation.id,
                title=obligation.title,
                severity=obligation.severity,
                applicability=item.status,
                status=status,
                yes=yes,
                no=no,
                asked=len(obligation.evidence_questions),
                reasoning=reasoning,
                refs=obligation.refs,
                citations=tuple(dict.fromkeys(register.get(r).ref for r in obligation.refs)),
            )
        )
    return out


# ----------------------------------------------------------------------------- 5 Explain


class GapDraft(BaseModel):
    model_config = ConfigDict(extra="forbid")

    explanation: str


def _passages(gap: ObligationAssessment, chunks_by_unit: Mapping[str, Sequence[Chunk]]) -> list:
    units = dict.fromkeys(c.split("(", 1)[0] for c in gap.citations)
    return [chunk for unit in units for chunk in chunks_by_unit.get(unit, ())]


def _rules_explanation(gap: ObligationAssessment, hint: str) -> GapExplanation:
    cited = "; ".join(gap.citations)
    return GapExplanation(
        obligation_id=gap.obligation_id,
        text=f"{gap.title} [{cited}]. {hint}",
        citations=gap.citations,
        source="rules",
    )


def explain(
    gaps: Sequence[ObligationAssessment],
    hints: Mapping[str, str],
    chunks_by_unit: Mapping[str, Sequence[Chunk]],
    corpus: CorpusIndex,
    router: ProviderRouter | None,
    prompt: str,
) -> tuple[list[GapExplanation], list[tuple[str, str, bool]]]:
    """A plain-language explanation of each gap, citing the law that sets the duty.

    The model sees only the provisions the obligation's register entries point to, and
    its explanation passes the same checks as Ask the Law (citations, figures, "need not"
    claims). If no model is available, it fails, or no citation survives, the
    explanation is the register's own wording with its confirmed references.

    Returns the explanations and the (provider, model, data left machine) of each call.
    """
    explanations: list[GapExplanation] = []
    used: list[tuple[str, str, bool]] = []
    for gap in gaps:
        hint = hints.get(gap.obligation_id, "")
        passages = _passages(gap, chunks_by_unit)
        if router is None or not passages:
            explanations.append(_rules_explanation(gap, hint))
            continue
        excerpts = "\n".join(
            f'<excerpt ref="{unit_label(c)}">\n{c.text}\n</excerpt>' for c in passages
        )
        messages = [
            Message(role="system", content=prompt),
            Message(
                role="user",
                content=(
                    f"<obligation>{gap.title}</obligation>\n"
                    f"<status>{gap.status.value}</status>\n<excerpts>\n{excerpts}\n</excerpts>"
                ),
            ),
        ]
        try:
            draft, result = router.generate_structured(messages, GapDraft)
        except ProviderError:
            explanations.append(_rules_explanation(gap, hint))
            continue
        used.append((result.provider, result.model, result.data_leaves_machine))
        checked = validate_citations(bracket_citations(plain(draft.explanation)), passages, corpus)
        figures = check_figures(checked.text, passages, corpus)
        claims = check_negative_claims(figures.text, passages)
        citations = tuple(dict.fromkeys(refs_in_brackets(claims.text)))
        if not citations:
            explanations.append(_rules_explanation(gap, hint))
            continue
        explanations.append(
            GapExplanation(
                obligation_id=gap.obligation_id,
                text=f"{claims.text} {hint}".strip(),
                citations=citations,
                source="model",
                removed_statements=(*figures.removed, *claims.removed),
                flagged_citations=tuple(c.written for c in checked.flagged),
            )
        )
    return explanations, used


# -------------------------------------------------------------------------- 6 Prioritise


def _window(gap: ObligationAssessment) -> str:
    if gap.severity is Severity.HIGH:
        return "30 days" if gap.status is Status.NOT_MET else "60 days"
    if gap.severity is Severity.MEDIUM:
        return "60 days"
    return "90 days"


def prioritise(
    assessments: Sequence[ObligationAssessment],
    hints: Mapping[str, str],
    car_due: date | None,
    today: date,
) -> list[PlanItem]:
    """A 30/60/90-day plan: high-severity gaps first, not met before partially met.

    A Compliance Audit Return due within the plan's 90 days goes in the window it falls in.
    """
    order = {Status.NOT_MET: 0, Status.PARTIALLY_MET: 1}
    gaps = sorted(
        (a for a in assessments if a.is_gap),
        key=lambda a: (-SEVERITY_WEIGHT[a.severity], order[a.status], a.obligation_id),
    )
    plan = [
        PlanItem(
            window=_window(gap),
            obligation_id=gap.obligation_id,
            action=hints.get(gap.obligation_id) or gap.title,
            severity=gap.severity,
        )
        for gap in gaps
    ]
    if car_due is not None and today <= car_due:
        days = (car_due - today).days
        if days <= 90:
            window = "30 days" if days <= 30 else "60 days" if days <= 60 else "90 days"
            plan.append(
                PlanItem(
                    window=window,
                    obligation_id=None,
                    action=f"File the Compliance Audit Return by {car_due:%-d %B %Y}, "
                    "through a licensed DPCO.",
                    severity=None,
                    due=car_due,
                )
            )
    rank = {"30 days": 0, "60 days": 1, "90 days": 2}
    return sorted(plan, key=lambda p: rank[p.window])


# ------------------------------------------------------------------------------ 7 Score


def score(assessments: Sequence[ObligationAssessment]) -> ReadinessScore:
    assessed = [a for a in assessments if a.status is not Status.UNKNOWN]
    unknown = len(assessments) - len(assessed)
    total = sum(SEVERITY_WEIGHT[a.severity] for a in assessments)
    best = sum(SEVERITY_WEIGHT[a.severity] for a in assessed)
    coverage = round(100 * best / total) if total else 0
    counts = {"assessed": len(assessed), "unknown": unknown, "coverage": coverage}
    if not assessments:
        return ReadinessScore(value=None, withheld="No obligation applies.", **counts)
    if coverage < MIN_COVERAGE:
        return ReadinessScore(
            value=None,
            withheld=f"Only {coverage}% of the applicable obligations could be assessed "
            f"(at least {MIN_COVERAGE}% is needed). Answer more of the evidence questions.",
            **counts,
        )
    got = sum(SEVERITY_WEIGHT[a.severity] * STATUS_CREDIT[a.status] for a in assessed)
    return ReadinessScore(value=round(100 * got / best), **counts)
