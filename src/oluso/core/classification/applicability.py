"""Which obligations apply to an organisation (brief Section 6.5, node 3), by rule.

Reads ``core/knowledge/obligations.yaml``. Each obligation lists conditions, all of
which must hold. Conditions come from the registration classification (is it of
major importance, does it file a CAR) or from simple yes/no facts about the
organisation (does it use processors, send data abroad). An unknown answer
makes an obligation "may apply" instead of dropping it, so an unanswered
question never hides a duty.

An obligation whose sources are not all confirmed (test_passed and
human_reviewed) is not assessed: it is listed as awaiting review, as the brief
requires.
"""

from __future__ import annotations

from collections.abc import Callable
from enum import StrEnum
from functools import lru_cache
from importlib import resources
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict

from oluso.core.classification.models import Classification, Decision
from oluso.core.knowledge.references import ReferenceRegister, load_reference_register

OBLIGATIONS_FILE = "obligations.yaml"


class ProfileFacts(BaseModel):
    """Yes/no facts about how the organisation handles data. ``None`` means unknown."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    has_website: bool | None = None
    uses_cookies: bool | None = None
    relies_on_consent: bool | None = None
    collects_directly: bool | None = None
    high_risk_processing: bool | None = None
    deploys_tracking_software: bool | None = None
    uses_processors: bool | None = None
    transfers_abroad: bool | None = None
    processes_children_data: bool | None = None
    processes_sensitive_data: bool | None = None


def _decided(decision: Decision) -> bool | None:
    return {Decision.YES: True, Decision.NO: False}.get(decision)


Condition = Callable[[Classification, ProfileFacts], bool | None]

CONDITIONS: dict[str, Condition] = {
    "always": lambda c, p: True,
    "major_importance": lambda c, p: _decided(c.major_importance),
    "registration_required": lambda c, p: _decided(c.registration),
    "files_car": lambda c, p: _decided(c.files_car),
    "renews_registration": lambda c, p: _decided(c.renews_registration_annually),
    **{name: (lambda c, p, name=name: getattr(p, name)) for name in ProfileFacts.model_fields},
}


class Severity(StrEnum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class Obligation(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str
    title: str
    refs: tuple[str, ...]
    applies_when: tuple[str, ...]
    evidence_questions: tuple[str, ...]
    evidence_artifacts: tuple[str, ...]
    severity: Severity
    remediation_hint: str
    related_documents: tuple[str, ...]


class ObligationsRegister(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    corpus_version: str
    effective_from: object
    obligations: tuple[Obligation, ...]


@lru_cache
def load_obligations() -> ObligationsRegister:
    text = resources.files("oluso.core.knowledge").joinpath(OBLIGATIONS_FILE).read_text("utf-8")
    return ObligationsRegister.model_validate(yaml.safe_load(text))


class Applicable(BaseModel):
    model_config = ConfigDict(frozen=True)

    obligation: Obligation
    status: Literal["applies", "may apply"]
    unknown: tuple[str, ...] = ()  # conditions whose answer is not known


class Applicability(BaseModel):
    model_config = ConfigDict(frozen=True)

    applicable: tuple[Applicable, ...]
    not_applicable: tuple[tuple[Obligation, str], ...]  # with the condition that failed
    awaiting_review: tuple[Obligation, ...]  # sources not yet confirmed: not assessed


def applicable_obligations(
    classification: Classification,
    profile: ProfileFacts,
    register: ReferenceRegister | None = None,
    obligations: ObligationsRegister | None = None,
) -> Applicability:
    register = register or load_reference_register()
    obligations = obligations or load_obligations()
    applicable: list[Applicable] = []
    not_applicable: list[tuple[Obligation, str]] = []
    awaiting: list[Obligation] = []
    for obligation in obligations.obligations:
        if not all(register.get(ref).usable for ref in obligation.refs):
            awaiting.append(obligation)
            continue
        if classification.act_applies is Decision.NO:
            # Outside the Act (NDPA s.3(1), household use): no obligation applies, not even
            # those marked "always".
            not_applicable.append((obligation, "act_applies"))
            continue
        answers = {c: CONDITIONS[c](classification, profile) for c in obligation.applies_when}
        failed = next((c for c, value in answers.items() if value is False), None)
        if failed is not None:
            not_applicable.append((obligation, failed))
            continue
        unknown = tuple(c for c, value in answers.items() if value is None)
        applicable.append(
            Applicable(
                obligation=obligation,
                status="may apply" if unknown else "applies",
                unknown=unknown,
            )
        )
    return Applicability(
        applicable=tuple(applicable),
        not_applicable=tuple(not_applicable),
        awaiting_review=tuple(awaiting),
    )
