"""What the registration classifier takes in and gives back.

Facts are about the organisation, never about individuals (brief Section 4.2).
Every fact can be unknown (``None``): the classifier then says what it cannot
decide instead of guessing.
"""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class Decision(StrEnum):
    YES = "yes"
    NO = "no"
    NEEDS_CONFIRMATION = "needs professional confirmation"


class Tier(StrEnum):
    UHL = "UHL"
    EHL = "EHL"
    OHL = "OHL"


TIER_ORDER = (Tier.UHL, Tier.EHL, Tier.OHL)  # highest first


class Basis(StrEnum):
    """How a tier was reached (brief Section 5.2: "which rule triggered it")."""

    LISTED_TYPE = "listed type"
    VOLUME = "number of data subjects"
    FACTORS = "four factors met"


class RegistrationFacts(BaseModel):
    """The organisational facts the classifier needs. Keys match registration_rules.yaml."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    household_only: bool = False
    keeps_filing_system: bool | None = None
    data_subjects_6_months: int | None = Field(default=None, ge=0)
    commercial_ict_services: bool | None = None
    sectors: frozenset[str] = frozenset()
    listed_types: frozenset[str] = frozenset()
    factors: frozenset[str] = frozenset()  # para. 2 factors answered yes, except volume ones
    # GAID Sch. 7 para. 4
    is_trader: bool | None = None
    is_artisan: bool | None = None
    staff_count: int | None = Field(default=None, ge=0)
    routine_contact_files_only: bool | None = None
    transmits_data_as_trade_object: bool | None = None
    social_media_community: bool = False
    # GAID Sch. 7 para. 6 and 7
    exempt_class: str | None = None
    processors_engaged_12_months: int | None = Field(default=None, ge=0)
    tenant_id: str | None = None


class Finding(BaseModel):
    """One statement in the result, with the register entries that support it."""

    model_config = ConfigDict(frozen=True)

    code: str
    text: str
    refs: tuple[str, ...] = ()
    needs_confirmation: bool = False


class Fee(BaseModel):
    model_config = ConfigDict(frozen=True)

    naira: int
    refs: tuple[str, ...]
    unclear: str | None = None  # set when the official text is unclear; never shown as certain


class Classification(BaseModel):
    """The classifier's answer. Every finding cites its register entries."""

    model_config = ConfigDict(frozen=True)

    act_applies: Decision
    major_importance: Decision
    registration: Decision
    tier: Tier | None
    tier_basis: tuple[Basis, ...]
    files_car: Decision
    renews_registration_annually: Decision
    registration_fee: Fee | None
    processor_fee: Fee | None
    car_fee: Fee | None
    findings: tuple[Finding, ...]
    reminders: tuple[Finding, ...]
    # Register entries a decision rested on that are not yet human-reviewed.
    unconfirmed_refs: tuple[str, ...]
    corpus_version: str

    @property
    def needs_confirmation(self) -> list[Finding]:
        return [f for f in self.findings if f.needs_confirmation]

    @property
    def refs(self) -> list[str]:
        """Every register entry cited, in order of first use."""
        seen: dict[str, None] = {}
        for finding in (*self.findings, *self.reminders):
            for ref in finding.refs:
                seen.setdefault(ref, None)
        return list(seen)
