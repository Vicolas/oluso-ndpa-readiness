"""Fictional organisations: what Olùṣọ́ assesses in the demo and the evaluation.

A profile describes an organisation at the level the NDPA and GAID care about:
sector, size, data subjects, systems, data categories, vendors, transfers, and
answers to the obligations' evidence questions. It never holds records about
individuals: the data inventory lists datasets, not people (brief Section 4.2).

The ground truth is written from the law, not from Olùṣọ́'s output: the expected
registration result with the provisions that decide it, and the obligations the
organisation was built to fail (its planted gaps). The classification and
gap-detection evaluations compare Olùṣọ́'s answers with it.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from oluso.core.classification.applicability import ProfileFacts
from oluso.core.classification.models import Decision, RegistrationFacts, Tier

DISCLAIMER = (
    "Fictional organisation for demonstration and evaluation. All names, places and data "
    "are invented; any resemblance to a real organisation is coincidental."
)


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class DataCategory(_Frozen):
    name: str
    sensitive: bool = False  # sensitive personal data as NDPA s.30 and s.65 define it


class System(_Frozen):
    """A place the organisation keeps personal data, and what it keeps there."""

    name: str
    people: str  # whose data, e.g. "customers"
    holds: tuple[str, ...]  # data category names
    shared_with: tuple[str, ...] = ()  # recipients that are not processors


class Vendor(_Frozen):
    """A processor the organisation engages, and the system it serves."""

    service: str
    country: str
    system: str
    has_agreement: bool


class Transfer(_Frozen):
    country: str
    purpose: str


class InventoryRow(_Frozen):
    """One system and the data it holds. Describes the data; never contains it."""

    system: str
    people: str
    categories: tuple[str, ...]
    sensitive: bool
    approx_people: int | None = Field(default=None, ge=0)  # None: not counted
    stored_in: str
    retention: str
    shared_with: str


class EvidenceAnswer(_Frozen):
    question: str
    answer: Literal["yes", "no"]
    note: str = ""


class OrganisationProfile(_Frozen):
    id: str
    name: str
    disclaimer: str = DISCLAIMER
    city: str
    state: str
    description: str
    sector_label: str
    staff_count: int = Field(ge=0)
    registration: RegistrationFacts
    practices: ProfileFacts
    systems: tuple[System, ...]
    data_categories: tuple[DataCategory, ...]
    vendors: tuple[Vendor, ...] = ()
    transfers: tuple[Transfer, ...] = ()
    # Answers to each applicable obligation's evidence questions, keyed by obligation id.
    evidence: dict[str, tuple[EvidenceAnswer, ...]] = {}
    inventory: tuple[InventoryRow, ...] = ()

    @model_validator(mode="after")
    def _consistent(self) -> OrganisationProfile:
        if self.disclaimer != DISCLAIMER:
            raise ValueError("every fictional organisation carries the standard disclaimer")
        if self.registration.staff_count not in (None, self.staff_count):
            raise ValueError("staff_count differs between the profile and its facts")
        if self.practices.uses_processors is not None and (
            self.practices.uses_processors != bool(self.vendors)
        ):
            raise ValueError("uses_processors must match whether vendors are listed")
        if self.practices.transfers_abroad is not None and (
            self.practices.transfers_abroad != bool(self.transfers)
        ):
            raise ValueError("transfers_abroad must match whether transfers are listed")
        sensitive = any(c.sensitive for c in self.data_categories)
        if self.practices.processes_sensitive_data not in (None, sensitive):
            raise ValueError("processes_sensitive_data must match the data categories")
        categories = {c.name for c in self.data_categories}
        held = {name for system in self.systems for name in system.holds}
        if held != categories:
            raise ValueError(
                f"every category must be held by a system, and only those: {held ^ categories}"
            )
        systems = {system.name for system in self.systems}
        if any(v.system not in systems for v in self.vendors):
            raise ValueError("every vendor must serve one of the listed systems")
        abroad = {(v.country, v.service) for v in self.vendors if v.country != "Nigeria"}
        if abroad != {(t.country, t.purpose) for t in self.transfers}:
            raise ValueError("transfers must be exactly the vendors outside Nigeria")
        return self


class ExpectedClassification(_Frozen):
    """What the law says about registration, decided by reading the GAID, not by Olùṣọ́."""

    act_applies: Decision
    major_importance: Decision
    registration: Decision
    tier: Tier | None
    registration_fee_naira: int | None
    # Register entries the answer must cite: the provisions that decide it.
    deciding_refs: tuple[str, ...]
    why: str  # one or two sentences, citing the provisions in canonical form


class GroundTruth(_Frozen):
    organisation_id: str
    disclaimer: str = DISCLAIMER
    expected: ExpectedClassification
    # Obligations that certainly apply (their conditions do not depend on the
    # classification) and that the organisation was built to fail or to meet.
    gaps: tuple[str, ...]
    met: tuple[str, ...]

    @model_validator(mode="after")
    def _disjoint(self) -> GroundTruth:
        if set(self.gaps) & set(self.met):
            raise ValueError("an obligation cannot be both a gap and met")
        return self
