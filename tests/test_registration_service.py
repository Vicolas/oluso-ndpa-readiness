"""The registration service adds the CAR date from config to the classification."""

from __future__ import annotations

from datetime import date

from oluso.core.classification.models import RegistrationFacts
from oluso.services.registration import _add_months, assess_registration

EHL = {
    "keeps_filing_system": True,
    "commercial_ict_services": False,
    "data_subjects_6_months": 2000,
    "is_trader": False,
    "is_artisan": False,
}


def test_established_before_june_2023_uses_the_configured_deadline() -> None:
    outcome = assess_registration(
        RegistrationFacts(**EHL), established_on=date(2015, 1, 1), today=date(2026, 12, 28)
    )
    assert outcome.classification.files_car.value == "yes"
    assert outcome.car_date.due == date(2027, 3, 31)
    assert outcome.car_date.confirmed and outcome.car_date.assumption is None


def test_unknown_founding_date_is_stated_as_an_assumption() -> None:
    # Found on the Mac: with no founding date the 31 March rule was used without saying so.
    outcome = assess_registration(RegistrationFacts(**EHL), today=date(2026, 12, 28))
    assert outcome.car_date.due == date(2027, 3, 31)
    assert "founding date was not given" in outcome.car_date.assumption
    assert "15 months" in outcome.car_date.assumption


def test_established_after_june_2023_gets_fifteen_months() -> None:
    outcome = assess_registration(
        RegistrationFacts(**EHL), established_on=date(2025, 11, 30), today=date(2026, 12, 28)
    )
    assert outcome.car_date.due == date(2027, 2, 28)
    assert outcome.car_date.refs == ("REF-CAR-ESTABLISHED-AFTER",)


def test_no_car_for_organisations_not_of_major_importance() -> None:
    small = {**EHL, "data_subjects_6_months": 50}
    assert assess_registration(RegistrationFacts(**small)).car_date is None


def test_add_months_handles_month_ends() -> None:
    assert _add_months(date(2024, 1, 31), 1) == date(2024, 2, 29)
    assert _add_months(date(2023, 10, 15), 15) == date(2025, 1, 15)


def test_passed_first_date_points_to_the_next_annual_deadline() -> None:
    # Found on the Mac: a newer organisation was given a first CAR date already past.
    outcome = assess_registration(
        RegistrationFacts(**EHL), established_on=date(2024, 1, 10), today=date(2026, 12, 28)
    )
    assert outcome.car_date.first_due_passed == date(2025, 4, 10)
    assert outcome.car_date.due == date(2027, 3, 31)
    assert not outcome.car_date.stale


def test_stale_configured_deadline_is_flagged() -> None:
    outcome = assess_registration(
        RegistrationFacts(**EHL), established_on=date(2015, 1, 1), today=date(2027, 6, 1)
    )
    assert outcome.car_date.stale
