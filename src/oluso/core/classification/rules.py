"""The registration and tier classifier (brief Section 5.2): rules, not model judgement.

Reads ``core/knowledge/registration_rules.yaml`` and answers four questions about
an organisation: is it of major importance, must it register, which class (UHL,
EHL, OHL) and what follows (fees, CAR or annual renewal). Each answer is yes, no
or "needs professional confirmation", with the rule that produced it.

Three principles, all from decisions already made for this project:

1. **Never pick one.** Where two provisions point different ways (a para. 1
   trigger and a para. 4 exception; a listed type and a volume band; listed types
   in two classes), the answer is "needs professional confirmation", citing both.
   This is how the U09 rule works: a small e-commerce trader with routine contact
   files is triggered by sector (para. 1(1)(c)) and excepted by para. 4(b), so it
   needs confirmation; one that does not fit para. 4(b) is designated by sector.
2. **No band, no answer.** Exactly 1,000 or 5,000 data subjects fall in no band
   of para. 3, so the class needs confirmation. The EHL CAR fee band printed
   "5,000-2,500" is shown with its doubt, never as certain.
3. **Only confirmed sources.** A decision resting on a register entry that is not
   yet human-reviewed becomes "needs professional confirmation", and the entry is
   listed in ``unconfirmed_refs``.
"""

from __future__ import annotations

from functools import lru_cache
from importlib import resources

import yaml
from pydantic import BaseModel, ConfigDict, Field

from oluso.core.classification.models import (
    TIER_ORDER,
    Basis,
    Classification,
    Decision,
    Fee,
    Finding,
    RegistrationFacts,
    Tier,
)
from oluso.core.knowledge.references import ReferenceRegister, load_reference_register

RULES_FILE = "registration_rules.yaml"
_NC = Decision.NEEDS_CONFIRMATION


# --------------------------------------------------------------------------- #
# The rules file
# --------------------------------------------------------------------------- #


class _Strict(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Band(_Strict):
    more_than: int
    less_than: int | None = None
    ref: str

    def contains(self, count: int) -> bool:
        return count > self.more_than and (self.less_than is None or count < self.less_than)


class Designation(_Strict):
    filing_system_ref: str
    household_refs: tuple[str, ...]
    volume_trigger: Band
    ict_trigger_ref: str
    sectors_ref: str
    sectors: dict[str, str]


class NotOfMajorImportance(_Strict):
    traders_no_transmission_ref: str
    small_traders_ref: str
    small_trader_staff_fewer_than: int
    social_community_ref: str


class Registration(_Strict):
    duty_refs: tuple[str, ...]
    exemption_refs: tuple[str, ...]
    exempt_classes: dict[str, str]
    still_applies_ref: str
    faith_sensitive_refs: tuple[str, ...]


class TierRule(_Strict):
    name: str
    listed_ref: str
    registration_fee: int
    listed_types: dict[str, str]
    volume: Band
    factors_ref: str
    factors: tuple[str, ...]


class Tiers(_Strict):
    UHL: TierRule
    EHL: TierRule
    OHL: TierRule
    factors_needed: int

    def of(self, tier: Tier) -> TierRule:
        return getattr(self, tier.value)


class ProcessorFee(_Strict):
    per_processor: int
    ref: str
    exception_refs: tuple[str, ...]


class Duty(_Strict):
    tiers: tuple[Tier, ...]
    refs: tuple[str, ...]


class AnnualDuties(_Strict):
    files_car: Duty
    renews_registration: Duty
    late_penalty_ref: str


class CarFeeBand(_Strict):
    at_least: int
    fee: int
    ref: str
    unclear: str | None = None


class RegistrationRules(_Strict):
    corpus_version: str
    effective_from: str | object
    designation: Designation
    not_of_major_importance: NotOfMajorImportance
    registration: Registration
    tiers: Tiers
    factor_labels: dict[str, str]
    processor_fee: ProcessorFee
    annual_duties: AnnualDuties
    car_fees: dict[Tier, list[CarFeeBand]] = Field(default_factory=dict)

    def tier_of_type(self, listed_type: str) -> Tier:
        for tier in TIER_ORDER:
            if listed_type in self.tiers.of(tier).listed_types:
                return tier
        raise ValueError(f"unknown listed type: {listed_type!r}")

    def all_ref_ids(self) -> set[str]:
        """Every register id this file names, for the integrity test."""
        found: set[str] = set()

        def walk(value: object) -> None:
            if isinstance(value, str) and value.startswith("REF-"):
                found.add(value)
            elif isinstance(value, dict):
                for item in value.values():
                    walk(item)
            elif isinstance(value, list | tuple):
                for item in value:
                    walk(item)

        walk(self.model_dump())
        return found


@lru_cache
def load_registration_rules() -> RegistrationRules:
    text = resources.files("oluso.core.knowledge").joinpath(RULES_FILE).read_text("utf-8")
    return RegistrationRules.model_validate(yaml.safe_load(text))


# --------------------------------------------------------------------------- #
# The classifier
# --------------------------------------------------------------------------- #


class _Notes:
    """Collects findings and remembers which cited entries are not yet confirmed."""

    def __init__(self, register: ReferenceRegister) -> None:
        self.register = register
        self.findings: list[Finding] = []
        self.reminders: list[Finding] = []
        self.unconfirmed: dict[str, None] = {}

    def confirmed(self, refs: tuple[str, ...] | list[str]) -> bool:
        ok = True
        for ref in refs:
            if not self.register.get(ref).usable:
                self.unconfirmed.setdefault(ref, None)
                ok = False
        return ok

    def add(self, code: str, text: str, refs=(), *, confirm: bool = False) -> bool:
        """Record a finding. Returns False if it needs confirmation, for whatever reason."""
        refs = tuple(refs)
        unconfirmed = not self.confirmed(refs)
        if unconfirmed:
            text += " (This rests on a provision not yet confirmed by human review.)"
        self.findings.append(
            Finding(code=code, text=text, refs=refs, needs_confirmation=confirm or unconfirmed)
        )
        return not (confirm or unconfirmed)

    def remind(self, code: str, text: str, refs=()) -> None:
        refs = tuple(refs)
        self.confirmed(refs)
        self.reminders.append(Finding(code=code, text=text, refs=refs))


def _check_keys(facts: RegistrationFacts, rules: RegistrationRules) -> None:
    known_types = {t for tier in TIER_ORDER for t in rules.tiers.of(tier).listed_types}
    checks = [
        (facts.sectors, set(rules.designation.sectors), "sector"),
        (facts.listed_types, known_types, "listed type"),
        (facts.factors, set(rules.factor_labels), "factor"),
    ]
    for given, known, kind in checks:
        if unknown := set(given) - known:
            raise ValueError(f"unknown {kind}: {sorted(unknown)}")
    if facts.exempt_class and facts.exempt_class not in rules.registration.exempt_classes:
        raise ValueError(f"unknown exempt class: {facts.exempt_class!r}")


def classify(
    facts: RegistrationFacts,
    rules: RegistrationRules | None = None,
    register: ReferenceRegister | None = None,
) -> Classification:
    rules = rules or load_registration_rules()
    register = register or load_reference_register()
    _check_keys(facts, rules)
    notes = _Notes(register)
    d, p4, tiers = rules.designation, rules.not_of_major_importance, rules.tiers

    def result(**decisions) -> Classification:
        defaults = {
            "tier": None,
            "tier_basis": (),
            "files_car": Decision.NO,
            "renews_registration_annually": Decision.NO,
            "registration_fee": None,
            "processor_fee": None,
            "car_fee": None,
        }
        return Classification(
            **{**defaults, **decisions},
            findings=tuple(notes.findings),
            reminders=tuple(notes.reminders),
            unconfirmed_refs=tuple(notes.unconfirmed),
            corpus_version=rules.corpus_version,
        )

    # 1. Purely personal or household processing: outside the Act altogether.
    if facts.household_only:
        ok = notes.add(
            "household",
            "Processing solely for personal or household purposes is outside the NDPA, so it "
            "cannot make an organisation of major importance.",
            d.household_refs,
        )
        answer = Decision.NO if ok else _NC
        return result(act_applies=answer, major_importance=answer, registration=answer)

    # 2. Designation (para. 1): a filing system plus any one of three triggers.
    count = facts.data_subjects_6_months
    triggers: list[tuple[str, tuple[str, ...]]] = []
    if count is not None and d.volume_trigger.contains(count):
        triggers.append(
            (
                f"it processes more than 200 data subjects' data in six months ({count:,})",
                (d.volume_trigger.ref,),
            )
        )
    if facts.commercial_ict_services:
        triggers.append(
            (
                "it provides commercial ICT services on devices holding others' data",
                (d.ict_trigger_ref,),
            )
        )
    if facts.sectors:
        names = ", ".join(d.sectors[s] for s in sorted(facts.sectors))
        triggers.append(
            (f"it processes personal data in a listed sector ({names})", (d.sectors_ref,))
        )
    trigger_refs = tuple(r for _, refs in triggers for r in refs)

    exceptions: list[tuple[str, str]] = []  # (wording, ref) of para. 4 items that fit
    trader_or_artisan = bool(facts.is_trader or facts.is_artisan)
    if trader_or_artisan and facts.transmits_data_as_trade_object is False:
        exceptions.append(
            (
                "a trader or artisan that does not pass personal data on as a trade object",
                p4.traders_no_transmission_ref,
            )
        )
    small_trader = (
        facts.is_trader
        and facts.staff_count is not None
        and facts.staff_count < p4.small_trader_staff_fewer_than
    )
    if (small_trader or facts.is_artisan) and facts.routine_contact_files_only is True:
        exceptions.append(
            (
                "a trader with fewer than 15 employees, or an artisan, keeping only routine "
                "contact files",
                p4.small_traders_ref,
            )
        )
    # Unknown is not no (ADR 0010): a trader or artisan whose remaining para. 4 facts are
    # unanswered may still fit an exception, and so may an organisation whose trader or
    # artisan status itself is unanswered.
    unknown_exception = (
        # Neither answered yes, and at least one not answered: para. 4 cannot be ruled out.
        (not trader_or_artisan and (facts.is_trader is None or facts.is_artisan is None))
        or (trader_or_artisan and facts.transmits_data_as_trade_object is None)
        or (
            (facts.is_artisan or (facts.is_trader and facts.staff_count is None))
            and facts.routine_contact_files_only is None
        )
        or (facts.is_trader and facts.staff_count is None and not facts.is_artisan)
    )
    if facts.social_media_community:
        exceptions.append(
            (
                "a community of friends, professionals or people of common interest on social "
                "media",
                p4.social_community_ref,
            )
        )

    if facts.keeps_filing_system is False:
        ok = notes.add(
            "no-filing-system",
            "Designation requires keeping or having access to a filing system for personal "
            "data, and the organisation reports none.",
            (d.filing_system_ref,),
        )
        major = Decision.NO if ok else _NC
    elif triggers or facts.listed_types:
        if exceptions:
            wording = "; ".join(w for w, _ in exceptions)
            reason = triggers[0][0] if triggers else "it is a listed type in para. 3"
            notes.add(
                "trigger-vs-exception",
                f"Para. 1 designates it because {reason}, but para. 4 says it is not of major "
                f"importance as {wording}. The two point different ways, so Olùṣọ́ does not "
                "pick one.",
                (*trigger_refs, *(ref for _, ref in exceptions)),
                confirm=True,
            )
            major = _NC
        elif unknown_exception:
            notes.add(
                "exception-unknown",
                "Para. 4 says some traders and artisans are not of major importance. Whether it "
                "applies here cannot be checked: whether the organisation is a trader or an "
                "artisan, its staff count, whether it keeps only routine contact files, or "
                "whether it passes personal data on, is not known.",
                (p4.traders_no_transmission_ref, p4.small_traders_ref),
                confirm=True,
            )
            major = _NC
        elif facts.keeps_filing_system is None:
            notes.add(
                "filing-system-unknown",
                "Designation also requires a filing system for personal data; whether the "
                "organisation keeps one is not known.",
                (d.filing_system_ref,),
                confirm=True,
            )
            major = _NC
        elif not triggers:
            notes.add(
                "listed-without-trigger",
                "It is a listed type in para. 3, but none of the para. 1 triggers is reported.",
                (d.filing_system_ref,),
                confirm=True,
            )
            major = _NC
        else:
            ok = notes.add(
                "designated",
                "Of major importance: it keeps a filing system for personal data and "
                + "; and ".join(reason for reason, _ in triggers)
                + ".",
                (d.filing_system_ref, *trigger_refs),
            )
            major = Decision.YES if ok else _NC
    elif count is None or facts.commercial_ict_services is None:
        notes.add(
            "triggers-unknown",
            "Whether it is of major importance cannot be decided: the number of data subjects "
            "in six months, or whether it provides commercial ICT services, is not known.",
            (d.volume_trigger.ref, d.ict_trigger_ref),
            confirm=True,
        )
        major = _NC
    else:
        ok = notes.add(
            "not-designated",
            "Not of major importance: none of the three para. 1 triggers applies (200 or fewer "
            "data subjects in six months, no commercial ICT services, no listed sector).",
            (d.volume_trigger.ref, d.ict_trigger_ref, d.sectors_ref),
        )
        for wording, ref in exceptions:
            notes.add("exception-agrees", f"Para. 4 agrees: it is {wording}.", (ref,))
        major = Decision.NO if ok else _NC

    if major is Decision.NO:
        return result(act_applies=Decision.YES, major_importance=major, registration=Decision.NO)

    # 3. Class (para. 2 and 3): listed type, volume band, or four factors.
    listed_tiers = sorted({rules.tier_of_type(t) for t in facts.listed_types}, key=TIER_ORDER.index)
    volume_tier = next(
        (t for t in TIER_ORDER if count is not None and tiers.of(t).volume.contains(count)), None
    )
    boundary = count in (1000, 5000)
    derived = {f"data_subjects_over_{n}" for n in (5000, 1000, 200) if count and count > n}
    reported = set(facts.factors) | derived
    factor_counts = {t: len(reported & set(tiers.of(t).factors)) for t in TIER_ORDER}

    tier: Tier | None = None
    basis: list[Basis] = []
    if len(listed_tiers) > 1:
        names = " and ".join(t.value for t in listed_tiers)
        notes.add(
            "listed-in-two-classes",
            f"Its listed types fall in different classes ({names}).",
            tuple(tiers.of(t).listed_ref for t in listed_tiers),
            confirm=True,
        )
    elif (
        listed_tiers
        and volume_tier is not None
        and TIER_ORDER.index(volume_tier) < TIER_ORDER.index(listed_tiers[0])
    ):
        # Read literally, para. 3(1)(b) puts every organisation not on the UHL list with
        # over 5,000 data subjects in UHL, and 3(1)(d) does the same for EHL. So a listed
        # OHL school with 6,000 pupils is OHL by its list and UHL by its numbers: the text
        # points both ways, and Olùṣọ́ does not pick one.
        listed = listed_tiers[0]
        notes.add(
            "volume-above-list",
            f"Its listed type puts it in {listed.value}, but its {count:,} data subjects in six "
            f"months put it in the higher class {volume_tier.value}: read literally, the volume "
            "band covers every organisation not on that class's own list.",
            (tiers.of(listed).listed_ref, tiers.of(volume_tier).volume.ref),
            confirm=True,
        )
    elif (
        listed_tiers
        and boundary
        and TIER_ORDER.index(Tier.UHL if count == 5000 else Tier.EHL)
        < TIER_ORDER.index(listed_tiers[0])
    ):
        # Exactly 1,000 or 5,000 falls in no band, but one of the two nearest bands is
        # higher than the listed class (a listed OHL school with exactly 5,000 pupils could
        # be UHL by numbers). Like "volume-above-list", the text may point both ways.
        listed = listed_tiers[0]
        upper = Tier.UHL if count == 5000 else Tier.EHL
        notes.add(
            "boundary-above-list",
            f"Its listed type puts it in {listed.value}, but exactly {count:,} data subjects "
            f"falls in no band of para. 3, and the band just above it is {upper.value}, a "
            "higher class: the class needs confirmation.",
            (tiers.of(listed).listed_ref, tiers.of(upper).volume.ref),
            confirm=True,
        )
    elif listed_tiers:
        tier = listed_tiers[0]
        basis.append(Basis.LISTED_TYPE)
        names = ", ".join(tiers.of(tier).listed_types[t] for t in sorted(facts.listed_types))
        refs = [tiers.of(tier).listed_ref]
        if volume_tier == tier:
            basis.append(Basis.VOLUME)
            refs.append(tiers.of(tier).volume.ref)
        if not notes.add("tier-listed", f"{tier.value}: listed type ({names}).", refs):
            tier = None
        elif volume_tier is not None and volume_tier != tier:
            # Only lower here (higher is handled above). A type the law names in a higher
            # list is not moved down by small numbers: the lower bands add organisations
            # "also" in a class, and the GAID's cross-references in 3(1)(d) and (f) are
            # copying slips (the Feb 2024 notice reads 3(1)(c) and 3(1)(e)).
            notes.add(
                "listed-over-volume",
                f"Its {count:,} data subjects in six months would put an unlisted organisation "
                f"in {volume_tier.value}. A type the law names in a higher class is classed by "
                "that list: the lower volume bands add organisations the lists do not name.",
                (tiers.of(tier).listed_ref, tiers.of(volume_tier).volume.ref),
            )
    elif boundary:
        bands = (
            '"over 200 but less than 1,000" and "over 1,000 but less than 5,000"'
            if count == 1000
            else '"over 1,000 but less than 5,000" and "over 5,000"'
        )
        notes.add(
            "volume-boundary",
            f"Exactly {count:,} data subjects falls in no band of para. 3 (the nearest bands "
            f"are {bands}), so the class needs confirmation.",
            (tiers.EHL.volume.ref, tiers.UHL.volume.ref, tiers.OHL.volume.ref),
            confirm=True,
        )
    elif volume_tier:
        tier = volume_tier
        basis.append(Basis.VOLUME)
        if not notes.add(
            "tier-volume",
            f"{tier.value}: {count:,} data subjects in six months.",
            (tiers.of(tier).volume.ref,),
        ):
            tier = None
    else:
        met = [t for t in TIER_ORDER if factor_counts[t] >= tiers.factors_needed]
        if met:
            tier = met[0]
            basis.append(Basis.FACTORS)
            if not notes.add(
                "tier-factors",
                f"{tier.value}: {factor_counts[tier]} of the para. 2 factors for "
                f"{tiers.of(tier).name} are reported (four suffice)"
                + (", the highest class whose factors are met." if len(met) > 1 else "."),
                (tiers.of(tier).factors_ref,),
            ):
                tier = None
        else:
            notes.add(
                "factors-short",
                "No listed type or volume band applies, and fewer than four factors of any "
                "class can be established.",
                tuple(tiers.of(t).factors_ref for t in TIER_ORDER),
                confirm=True,
            )

    # 4. Registration, and the exempt classes (para. 6: registration only).
    registration = major
    reg = rules.registration
    if facts.exempt_class:
        name = reg.exempt_classes[facts.exempt_class]
        ok = notes.add(
            "exempt-from-registration",
            f"{name} are exempt from registration only. The rest of the NDPA still applies.",
            reg.exemption_refs,
        )
        registration = Decision.NO if ok and major is Decision.YES else _NC
        notes.remind(
            "act-still-applies",
            "The exemption covers registration only: the NDPA still applies to its processing.",
            (reg.still_applies_ref,),
        )
        if facts.exempt_class == "faith_based":
            notes.remind(
                "religious-data-sensitive",
                "Information about members' religious or similar beliefs is sensitive personal "
                "data, which may be processed only on the grounds the NDPA lists.",
                reg.faith_sensitive_refs,
            )
    elif major is Decision.YES:
        ok = notes.add("must-register", "It must register with the Commission.", reg.duty_refs)
        registration = Decision.YES if ok else _NC

    # 5. Annual duties and fees.
    duties = rules.annual_duties
    files_car = renews = _NC if tier is None else Decision.NO
    if tier is not None:
        if tier in duties.files_car.tiers:
            files_car = registration if registration is not Decision.NO else _NC
            notes.add(
                "files-car",
                f"As {tier.value}, it files Compliance Audit Returns every year, through a "
                "licensed DPCO unless the Commission approves otherwise.",
                duties.files_car.refs,
                confirm=files_car is _NC,
            )
        if tier in duties.renews_registration.tiers:
            renews = registration if registration is not Decision.NO else _NC
            notes.add(
                "renews-registration",
                "As OHL, it renews its registration every year and does not file a CAR.",
                duties.renews_registration.refs,
                confirm=renews is _NC,
            )
    if facts.exempt_class and tier in duties.files_car.tiers:
        notes.add(
            "exempt-car-unclear",
            "The exemption is from registration; the GAID does not say whether CAR filing "
            "still applies to exempt classes.",
            reg.exemption_refs,
            confirm=True,
        )

    registration_fee = processor_fee = car_fee = None
    if tier is not None and registration is not Decision.NO and not facts.exempt_class:
        rule = tiers.of(tier)
        registration_fee = Fee(naira=rule.registration_fee, refs=(rule.listed_ref,))
        if tier is Tier.UHL and facts.processors_engaged_12_months is not None:
            fee = rules.processor_fee
            processor_fee = Fee(
                naira=fee.per_processor * facts.processors_engaged_12_months, refs=(fee.ref,)
            )
            notes.add(
                "processor-fee",
                f"As UHL it pays N{fee.per_processor:,} for each processor engaged in twelve "
                "months, except a replacement processor in the same twelve months, or a "
                "processor whose OHL renewal it pays.",
                (fee.ref, *fee.exception_refs),
            )
        if tier in rules.car_fees and count is not None and files_car is not Decision.NO:
            band = next(b for b in rules.car_fees[tier] if count >= b.at_least)
            confirmed = notes.confirmed((band.ref,))
            car_fee = Fee(
                naira=band.fee,
                refs=(band.ref,),
                unclear=band.unclear if (band.unclear or not confirmed) else None,
            )
            notes.add(
                "car-fee-period",
                "Schedule 10 sets the CAR filing fee by number of data subjects without stating "
                "a period; this uses the six-month figure given. Late filing costs 50% of the "
                "filing fee.",
                (band.ref, duties.late_penalty_ref) if confirmed else (duties.late_penalty_ref,),
            )

    return result(
        act_applies=Decision.YES,
        major_importance=major,
        registration=registration,
        tier=tier,
        tier_basis=tuple(basis),
        files_car=files_car,
        renews_registration_annually=renews,
        registration_fee=registration_fee,
        processor_fee=processor_fee,
        car_fee=car_fee,
    )
