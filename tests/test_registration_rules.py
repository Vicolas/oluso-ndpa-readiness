"""The registration and tier classifier: GAID Sch. 7 and 10, including every unclear case.

Each test names the provision it exercises. "Confirmed" tests use a register in which
every entry counts as human-reviewed, so they test the rules themselves; other tests use
the real register, to prove that unreviewed sources lead to "needs professional confirmation".
"""

from __future__ import annotations

from functools import lru_cache

import pytest

from oluso.core.classification.models import Basis, Decision, RegistrationFacts, Tier
from oluso.core.classification.rules import classify, load_registration_rules
from oluso.core.knowledge.references import ReferenceRegister, load_reference_register

NC = Decision.NEEDS_CONFIRMATION


@lru_cache
def all_reviewed() -> ReferenceRegister:
    """The real register with every entry treated as reviewed, to test the rules alone.

    EHL band B stays unreviewed: it is unclear in the official text, not merely unreviewed.
    """
    real = load_reference_register()
    entries = [
        e.model_copy(update={"human_reviewed": e.id != "REF-CAR-FEE-EHL-B"})
        for e in real.references
    ]
    return real.model_copy(update={"references": entries})


def facts(**values) -> RegistrationFacts:
    # Neither a trader nor an artisan unless a test says so, so para. 4 is answered.
    base = {
        "keeps_filing_system": True,
        "commercial_ict_services": False,
        "is_trader": False,
        "is_artisan": False,
    }
    return RegistrationFacts(**{**base, **values})


def ok(**values):
    return classify(facts(**values), register=all_reviewed())


# --------------------------------------------------------------------------- #
# The rules file matches the corpus lists
# --------------------------------------------------------------------------- #


def test_rules_file_lists_match_the_register_counts() -> None:
    rules, register = load_registration_rules(), load_reference_register()
    assert len(rules.designation.sectors) == register.get("REF-REG-LISTED-SECTORS").items.count
    for tier, ref in (("UHL", "REF-UHL"), ("EHL", "REF-EHL"), ("OHL", "REF-OHL")):
        rule = rules.tiers.of(Tier(tier))
        assert len(rule.listed_types) == register.get(f"{ref}-LIST-AND-FEE").items.count
        assert len(rule.factors) == register.get(f"{ref}-FACTORS").items.count
    assert len(rules.registration.exempt_classes) == 5


def test_every_rule_cites_a_register_entry_that_exists() -> None:
    register = load_reference_register()
    ids = {e.id for e in register.references}
    assert load_registration_rules().all_ref_ids() <= ids


def test_unknown_keys_are_refused() -> None:
    with pytest.raises(ValueError, match="unknown sector"):
        classify(facts(sectors={"farming"}))


# --------------------------------------------------------------------------- #
# Designation (para. 1) and the household exclusion
# --------------------------------------------------------------------------- #


def test_household_processing_is_outside_the_act() -> None:
    result = ok(household_only=True)
    assert result.act_applies is Decision.NO and result.registration is Decision.NO


def test_more_than_200_in_six_months_designates() -> None:
    assert ok(data_subjects_6_months=201).major_importance is Decision.YES
    assert ok(data_subjects_6_months=200).major_importance is Decision.NO


def test_commercial_ict_services_designate() -> None:
    result = ok(data_subjects_6_months=10, commercial_ict_services=True)
    assert result.major_importance is Decision.YES


def test_listed_sector_designates() -> None:
    result = ok(data_subjects_6_months=10, sectors={"health"})
    assert result.major_importance is Decision.YES


def test_no_filing_system_means_not_designated() -> None:
    result = ok(keeps_filing_system=False, data_subjects_6_months=9000)
    assert result.major_importance is Decision.NO


def test_unknown_volume_needs_confirmation() -> None:
    assert ok(data_subjects_6_months=None).major_importance is NC


# --------------------------------------------------------------------------- #
# Para. 4 exceptions and the U09 rule (user decisions 2026-12-14 and 2026-12-28)
# --------------------------------------------------------------------------- #


def test_u09_small_ecommerce_trader_with_routine_files_needs_confirmation() -> None:
    result = ok(
        data_subjects_6_months=150,
        sectors={"e_commerce"},
        is_trader=True,
        staff_count=6,
        routine_contact_files_only=True,
    )
    assert result.major_importance is NC and result.registration is NC
    conflict = next(f for f in result.findings if f.code == "trigger-vs-exception")
    assert "REF-REG-LISTED-SECTORS" in conflict.refs
    assert "REF-NOT-MAJOR-SMALL-TRADERS" in conflict.refs


def test_u09_where_para_4b_does_not_fit_the_sector_rule_stands() -> None:
    result = ok(
        data_subjects_6_months=150,
        sectors={"e_commerce"},
        is_trader=True,
        staff_count=40,
        routine_contact_files_only=False,
        transmits_data_as_trade_object=True,
    )
    assert result.major_importance is Decision.YES
    assert result.registration is Decision.YES


def test_para_4b_needs_fewer_than_15_staff() -> None:
    result = ok(
        data_subjects_6_months=150,
        sectors={"e_commerce"},
        is_trader=True,
        staff_count=15,
        routine_contact_files_only=True,
        transmits_data_as_trade_object=True,
    )
    assert result.major_importance is Decision.YES


def test_para_4a_counts_like_4b() -> None:
    # The law gives para. 4(a), (b) and (c) the same standing, so a trader that does not
    # pass personal data on, in a listed sector, needs confirmation too.
    result = ok(
        data_subjects_6_months=150,
        sectors={"e_commerce"},
        is_trader=True,
        staff_count=40,
        routine_contact_files_only=False,
        transmits_data_as_trade_object=False,
    )
    assert result.major_importance is NC
    conflict = next(f for f in result.findings if f.code == "trigger-vs-exception")
    assert "REF-NOT-MAJOR-TRADERS-NO-TRANSMISSION" in conflict.refs


def test_unknown_staff_count_is_not_treated_as_no() -> None:
    # Found on the Mac: an unknown staff count gave a small trader a firm "must register".
    result = ok(
        data_subjects_6_months=150,
        sectors={"e_commerce"},
        is_trader=True,
        transmits_data_as_trade_object=True,
    )
    assert result.major_importance is NC
    assert any(f.code == "exception-unknown" for f in result.needs_confirmation)


def test_unknown_trader_status_is_not_treated_as_no() -> None:
    result = ok(data_subjects_6_months=3000, is_trader=None, is_artisan=None)
    assert result.major_importance is NC


def test_para_4_agrees_when_no_trigger_applies() -> None:
    result = ok(data_subjects_6_months=40, is_artisan=True, routine_contact_files_only=True)
    assert result.major_importance is Decision.NO
    assert any(f.code == "exception-agrees" for f in result.findings)


def test_a_rule_on_an_unreviewed_entry_needs_confirmation() -> None:
    # Any decision resting on an entry not yet human-reviewed degrades to "needs
    # professional confirmation". Shown here by un-reviewing the sector trigger.
    real = load_reference_register()
    entries = [
        e.model_copy(update={"human_reviewed": e.id != "REF-REG-LISTED-SECTORS"})
        for e in real.references
    ]
    register = real.model_copy(update={"references": entries})
    result = classify(facts(data_subjects_6_months=150, sectors={"e_commerce"}), register=register)
    assert result.major_importance is NC
    assert "REF-REG-LISTED-SECTORS" in result.unconfirmed_refs


# --------------------------------------------------------------------------- #
# Class: listed type, volume band, four factors
# --------------------------------------------------------------------------- #


def test_listed_type_sets_the_class_and_fee() -> None:
    result = ok(data_subjects_6_months=150, listed_types={"fintech"}, sectors={"financial"})
    assert result.tier is Tier.UHL and result.tier_basis == (Basis.LISTED_TYPE,)
    assert result.registration_fee.naira == 250_000


def test_listed_type_and_volume_agreeing_are_both_recorded() -> None:
    result = ok(data_subjects_6_months=6000, listed_types={"fintech"}, sectors={"financial"})
    assert result.tier_basis == (Basis.LISTED_TYPE, Basis.VOLUME)


def test_numbers_below_the_listed_class_need_confirmation() -> None:
    # A fintech (UHL list) with 300 users is also OHL by para. 3(1)(f); the GAID does not say
    # which applies, so Olùṣọ́ does not pick (owner's decision, 2026-12-29).
    result = ok(data_subjects_6_months=300, listed_types={"fintech"}, sectors={"financial"})
    assert result.tier is None and result.registration_fee is None
    note = next(f for f in result.needs_confirmation if f.code == "volume-differs-from-list")
    assert "lower class OHL" in note.text


@pytest.mark.parametrize(
    ("count", "tier", "fee"),
    [
        (201, Tier.OHL, 10_000),
        (999, Tier.OHL, 10_000),
        (1001, Tier.EHL, 100_000),
        (4999, Tier.EHL, 100_000),
        (5001, Tier.UHL, 250_000),
    ],
)
def test_volume_bands(count: int, tier: Tier, fee: int) -> None:
    result = ok(data_subjects_6_months=count)
    assert result.tier is tier and result.tier_basis == (Basis.VOLUME,)
    assert result.registration_fee.naira == fee


@pytest.mark.parametrize("count", [1000, 5000])
def test_exact_band_edges_need_confirmation(count: int) -> None:
    result = ok(data_subjects_6_months=count)
    assert result.tier is None
    assert any(f.code == "volume-boundary" for f in result.needs_confirmation)


def test_numbers_above_the_listed_class_need_confirmation() -> None:
    # Read literally, para. 3(1)(b) puts any organisation not on the UHL list with over
    # 5,000 data subjects in UHL: a microfinance bank (EHL list) with 8,000 is both.
    result = ok(data_subjects_6_months=8000, listed_types={"microfinance_bank"})
    assert result.tier is None and result.registration_fee is None
    note = next(f for f in result.needs_confirmation if f.code == "volume-differs-from-list")
    assert "higher class UHL" in note.text


def test_large_primary_school_needs_confirmation_not_ohl() -> None:
    # Found on the Mac: a school with 6,000 pupils must not be shown OHL (N10,000) as certain.
    result = ok(
        data_subjects_6_months=6000,
        listed_types={"school_primary_secondary"},
        sectors={"education"},
    )
    assert result.tier is None and result.registration_fee is None


def test_half_answered_trader_questions_are_not_no() -> None:
    # Found on the Mac: "not a trader" with the artisan question unanswered gave "must register".
    result = ok(data_subjects_6_months=3000, is_trader=False, is_artisan=None)
    assert result.major_importance is NC


@pytest.mark.parametrize(
    ("count", "listed", "sectors"),
    [
        (5000, {"school_primary_secondary"}, {"education"}),  # found on the Mac
        (1000, {"school_primary_secondary"}, {"education"}),
        (5000, {"microfinance_bank"}, set()),
        (1000, {"microfinance_bank"}, set()),
        (5000, {"fintech"}, {"financial"}),
    ],
)
def test_exact_band_edge_with_a_listed_type_needs_confirmation(
    count: int, listed: set[str], sectors: set[str]
) -> None:
    # Exactly 1,000 or 5,000 falls in no band: a gap Olùṣọ́ does not fill, listed or not.
    result = ok(data_subjects_6_months=count, listed_types=listed, sectors=sectors)
    assert result.tier is None and result.registration_fee is None
    assert any(f.code == "boundary-with-list" for f in result.needs_confirmation)


@pytest.mark.parametrize(
    ("listed", "sectors"),
    [
        ({"school_primary_secondary"}, {"education"}),
        ({"microfinance_bank"}, set()),
        ({"fintech"}, {"financial"}),
    ],
)
def test_listed_type_with_unknown_numbers_needs_confirmation(
    listed: set[str], sectors: set[str]
) -> None:
    # Found on the Mac: a blank number of data subjects still gave a firm class and fee.
    result = ok(data_subjects_6_months=None, listed_types=listed, sectors=sectors)
    assert result.tier is None and result.registration_fee is None
    assert any(f.code == "count-unknown-with-list" for f in result.needs_confirmation)


def test_listed_type_with_numbers_in_the_same_class_is_firm() -> None:
    result = ok(data_subjects_6_months=3000, listed_types={"microfinance_bank"})
    assert result.tier is Tier.EHL and result.tier_basis == (Basis.LISTED_TYPE, Basis.VOLUME)
    assert result.registration_fee.naira == 100_000


def test_listed_types_in_two_classes_need_confirmation() -> None:
    result = ok(data_subjects_6_months=300, listed_types={"fintech", "microfinance_bank"})
    assert result.tier is None


def test_four_factors_set_the_class_when_nothing_else_does() -> None:
    result = ok(
        data_subjects_6_months=100,
        sectors={"health"},
        factors={
            "sensitive_data",
            "vulnerable_data_subjects",
            "systematic_or_automated",
            "technical_organisational_measures",
        },
    )
    assert result.tier is Tier.OHL and result.tier_basis == (Basis.FACTORS,)


def test_fewer_than_four_factors_need_confirmation() -> None:
    result = ok(data_subjects_6_months=100, sectors={"health"}, factors={"sensitive_data"})
    assert result.tier is None
    assert result.registration is Decision.YES  # designated, but the class is unclear


# --------------------------------------------------------------------------- #
# Registration exemptions (para. 6) and the faith-based reminders
# --------------------------------------------------------------------------- #


def test_faith_based_organisation_is_exempt_from_registration_only() -> None:
    result = ok(data_subjects_6_months=1500, exempt_class="faith_based")
    assert result.major_importance is Decision.YES
    assert result.registration is Decision.NO
    assert result.registration_fee is None
    reminders = {r.code: r.refs for r in result.reminders}
    assert reminders["act-still-applies"] == ("REF-NDPA-APPLICATION",)
    assert "REF-NDPA-SENSITIVE-DEFINITION" in reminders["religious-data-sensitive"]


def test_exempt_body_is_never_shown_a_registration_fee() -> None:
    # Found on the Mac: a church with unanswered trader questions was shown N100,000.
    result = ok(
        data_subjects_6_months=1500, exempt_class="faith_based", is_trader=None, is_artisan=None
    )
    assert result.registration_fee is None


def test_exempt_class_car_question_is_flagged() -> None:
    result = ok(data_subjects_6_months=1500, exempt_class="faith_based")
    assert any(f.code == "exempt-car-unclear" for f in result.needs_confirmation)


# --------------------------------------------------------------------------- #
# Annual duties and fees
# --------------------------------------------------------------------------- #


def test_uhl_and_ehl_file_car_ohl_renews() -> None:
    ehl = ok(data_subjects_6_months=2000)
    assert ehl.files_car is Decision.YES and ehl.renews_registration_annually is Decision.NO
    ohl = ok(data_subjects_6_months=500)
    assert ohl.files_car is Decision.NO and ohl.renews_registration_annually is Decision.YES


def test_uhl_processor_fee() -> None:
    result = ok(data_subjects_6_months=6000, processors_engaged_12_months=3)
    assert result.processor_fee.naira == 15_000


@pytest.mark.parametrize(
    ("count", "fee"), [(60_000, 1_000_000), (30_000, 750_000), (6_000, 500_000)]
)
def test_uhl_car_fee_bands(count: int, fee: int) -> None:
    result = ok(data_subjects_6_months=count)
    assert result.car_fee.naira == fee and result.car_fee.unclear is None


def test_ehl_band_b_fee_is_never_certain() -> None:
    result = ok(data_subjects_6_months=3000)
    assert result.car_fee.naira == 200_000
    assert "unclear in the official text" in result.car_fee.unclear
    assert "REF-CAR-FEE-EHL-B" in result.unconfirmed_refs


def test_ehl_band_c_fee() -> None:
    result = ok(data_subjects_6_months=2000)
    assert result.car_fee.naira == 100_000 and result.car_fee.unclear is None


def test_every_finding_cites_its_sources() -> None:
    result = ok(data_subjects_6_months=3000, listed_types={"microfinance_bank"})
    assert all(f.refs for f in result.findings)
