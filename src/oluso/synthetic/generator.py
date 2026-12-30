"""Generate fictional organisations and their ground truth from archetypes.

Deterministic: the same archetype and seed always give the same organisation, so
the showcase and the evaluation set can be regenerated and compared byte for byte.

What varies is only what cannot change the registration result: the name, city,
the exact staff and data-subject numbers inside the archetype's ranges, and which
obligations are planted as gaps. The expected result is the archetype's, written
from the law.
"""

from __future__ import annotations

import random
from functools import lru_cache
from importlib import resources
from typing import Any

import yaml
from pydantic import BaseModel, ConfigDict

from oluso.core.classification.applicability import ProfileFacts, load_obligations
from oluso.core.classification.models import RegistrationFacts
from oluso.core.organisation import (
    DataCategory,
    EvidenceAnswer,
    ExpectedClassification,
    GroundTruth,
    InventoryRow,
    OrganisationProfile,
    System,
    Transfer,
    Vendor,
)

ARCHETYPES_FILE = "archetypes.yaml"
GAPS_MIN, GAPS_MAX = 3, 6
# Every organisation with staff keeps staff records; the archetypes need not repeat it.
STAFF_CATEGORY = "Staff records, bank details and payroll"
STAFF_SYSTEM = "HR and payroll files"
# The committed evaluation set: one organisation per evaluation archetype.
EVAL_SEED = 2027


class _Spec(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class SystemSpec(_Spec):
    name: str
    holds: tuple[str, ...]
    shared_with: tuple[str, ...] = ()


class VendorSpec(_Spec):
    service: str
    country: str
    system: str


class Archetype(_Spec):
    id: str
    kind: str  # "showcase" or "eval"
    seed: int | None = None
    name: str | None = None  # showcase: fixed name
    suffix: str | None = None  # eval: added to an invented stem
    city: tuple[str, str] | None = None
    description: str
    sector_label: str
    staff: tuple[int, int]
    data_subjects: tuple[int, int] | None  # None: the organisation has not counted
    people: str
    registration: dict[str, Any]
    practices: dict[str, bool]
    data_categories: tuple[DataCategory, ...]
    systems: tuple[SystemSpec, ...]
    vendors: tuple[VendorSpec, ...] = ()
    gaps: tuple[str, ...] | None = None  # showcase: fixed gaps
    no_gaps: bool = False  # outside the Act: nothing to assess
    expected: ExpectedClassification


class ArchetypeFile(_Spec):
    cities: tuple[tuple[str, str], ...]
    name_stems: tuple[str, ...]
    plantable_when_applicable: tuple[str, ...]
    archetypes: tuple[Archetype, ...]


@lru_cache
def load_archetypes() -> ArchetypeFile:
    text = resources.files("oluso.synthetic").joinpath(ARCHETYPES_FILE).read_text("utf-8")
    return ArchetypeFile.model_validate(yaml.safe_load(text))


def eval_count() -> int:
    return sum(1 for a in load_archetypes().archetypes if a.kind == "eval")


def _registration_facts(a: Archetype, staff: int, subjects: int | None) -> RegistrationFacts:
    base: dict[str, Any] = {
        "keeps_filing_system": not a.registration.get("household_only", False),
        "data_subjects_6_months": subjects,
        "commercial_ict_services": False,
        "is_trader": False,
        "is_artisan": False,
        "staff_count": staff,
    }
    return RegistrationFacts(**{**base, **a.registration})


def certainly_applicable(practices: ProfileFacts, plantable: tuple[str, ...]) -> list[str]:
    """Plantable obligations whose every condition is certainly true for this profile."""
    out = []
    for obligation in load_obligations().obligations:
        if obligation.id not in plantable:
            continue
        if all(c == "always" or getattr(practices, c) is True for c in obligation.applies_when):
            out.append(obligation.id)
    return out


def _evidence(
    applicable: list[str], gaps: set[str], rng: random.Random
) -> dict[str, tuple[EvidenceAnswer, ...]]:
    """Answers to each obligation's evidence questions.

    A gap fails at one question and every question after it: the later questions build
    on the earlier ones ("reviewed the policy" after "has a policy"), so a "yes" after a
    "no" would contradict itself.
    """
    by_id = {o.id: o for o in load_obligations().obligations}
    evidence: dict[str, tuple[EvidenceAnswer, ...]] = {}
    for oid in applicable:
        questions = by_id[oid].evidence_questions
        failing = rng.randrange(len(questions)) if oid in gaps else len(questions)
        evidence[oid] = tuple(
            EvidenceAnswer(question=q, answer="no", note="Not in place.")
            if i >= failing
            else EvidenceAnswer(question=q, answer="yes")
            for i, q in enumerate(questions)
        )
    return evidence


def _inventory(
    systems: tuple[System, ...],
    categories: tuple[DataCategory, ...],
    vendors: tuple[Vendor, ...],
    subjects: int | None,
    staff: int,
    gaps: set[str],
) -> tuple[InventoryRow, ...]:
    sensitive = {c.name for c in categories if c.sensitive}
    rows = []
    for system in systems:
        mine = [v for v in vendors if v.system == system.name]
        abroad = next((v.country for v in mine if v.country != "Nigeria"), "Nigeria")
        recipients = [v.service for v in mine] + list(system.shared_with)
        rows.append(
            InventoryRow(
                system=system.name,
                people=system.people,
                categories=system.holds,
                sensitive=any(c in sensitive for c in system.holds),
                approx_people=staff if system.name == STAFF_SYSTEM else subjects,
                stored_in=abroad,
                retention="Not defined"
                if "OBL-RETENTION-001" in gaps
                else "Six years, then deleted",
                shared_with="; ".join(recipients) or "No one",
            )
        )
    return tuple(rows)


def generate(
    a: Archetype, seed: int, name: str | None = None
) -> tuple[OrganisationProfile, GroundTruth]:
    spec = load_archetypes()
    rng = random.Random(seed)  # noqa: S311 (reproducible sample data, not security)
    staff = rng.randint(*a.staff)
    subjects = rng.randint(*a.data_subjects) if a.data_subjects else None
    city = a.city or rng.choice(spec.cities)
    name = name or a.name or f"{rng.choice(spec.name_stems)} {a.suffix}"

    categories = a.data_categories
    systems = tuple(
        System(name=s.name, people=a.people, holds=s.holds, shared_with=s.shared_with)
        for s in a.systems
    )
    if staff and not a.no_gaps:
        categories = (*categories, DataCategory(name=STAFF_CATEGORY))
        systems = (*systems, System(name=STAFF_SYSTEM, people="staff", holds=(STAFF_CATEGORY,)))

    practices = ProfileFacts(
        **a.practices,
        uses_processors=bool(a.vendors),
        transfers_abroad=any(v.country != "Nigeria" for v in a.vendors),
        processes_sensitive_data=any(c.sensitive for c in categories),
    )
    applicable = (
        [] if a.no_gaps else certainly_applicable(practices, spec.plantable_when_applicable)
    )
    if a.gaps is not None:
        unknown = set(a.gaps) - set(applicable)
        if unknown:
            raise ValueError(f"{a.id}: fixed gaps that do not certainly apply: {sorted(unknown)}")
        gaps = list(a.gaps)
    elif applicable:
        gaps = rng.sample(applicable, rng.randint(GAPS_MIN, min(GAPS_MAX, len(applicable))))
    else:
        gaps = []
    gap_set = set(gaps)

    vendors = tuple(
        Vendor(
            service=v.service,
            country=v.country,
            system=v.system,
            has_agreement="OBL-PROCESSORS-001" not in gap_set,
        )
        for v in a.vendors
    )
    profile = OrganisationProfile(
        id=a.id if a.kind == "showcase" else f"{a.id}-{seed}",
        name=name,
        city=city[0],
        state=city[1],
        description=a.description,
        sector_label=a.sector_label,
        staff_count=staff,
        registration=_registration_facts(a, staff, subjects),
        practices=practices,
        systems=systems,
        data_categories=categories,
        vendors=vendors,
        transfers=tuple(
            Transfer(country=v.country, purpose=v.service)
            for v in vendors
            if v.country != "Nigeria"
        ),
        evidence=_evidence(applicable, gap_set, rng),
        inventory=_inventory(systems, categories, vendors, subjects, staff, gap_set),
    )
    truth = GroundTruth(
        organisation_id=profile.id,
        expected=a.expected,
        gaps=tuple(sorted(gaps)),
        met=tuple(sorted(set(applicable) - gap_set)),
    )
    return profile, truth


def showcase() -> list[tuple[OrganisationProfile, GroundTruth]]:
    return [generate(a, a.seed or 0) for a in load_archetypes().archetypes if a.kind == "showcase"]


def evaluation_set(count: int, seed: int) -> list[tuple[OrganisationProfile, GroundTruth]]:
    """``count`` organisations, cycling through the evaluation archetypes in order.

    Names are drawn without repeats while stems last, so every organisation in a set is
    distinguishable.
    """
    spec = load_archetypes()
    kinds = [a for a in spec.archetypes if a.kind == "eval"]
    rng = random.Random(seed)  # noqa: S311 (reproducible sample data, not security)
    stems = list(spec.name_stems)
    rng.shuffle(stems)
    out = []
    for i in range(count):
        a = kinds[i % len(kinds)]
        out.append(generate(a, seed + i, name=f"{stems[i % len(stems)]} {a.suffix}"))
    return out
