"""The registration service adds the CAR date from config to the classification."""

from __future__ import annotations

from datetime import date

from oluso.core.classification.models import RegistrationFacts
from oluso.services.registration import _add_months, assess_registration

EHL = {
    "keeps_filing_system": True,
    "commercial_ict_services": False,
    "data_subjects_6_months": 2000,
}


def test_established_before_june_2023_uses_the_configured_deadline() -> None:
    outcome = assess_registration(RegistrationFacts(**EHL), established_on=date(2015, 1, 1))
    assert outcome.car_date.due == date(2027, 3, 31)
    assert outcome.car_date.confirmed


def test_established_after_june_2023_gets_fifteen_months() -> None:
    outcome = assess_registration(RegistrationFacts(**EHL), established_on=date(2025, 11, 30))
    assert outcome.car_date.due == date(2027, 2, 28)
    assert outcome.car_date.refs == ("REF-CAR-ESTABLISHED-AFTER",)


def test_no_car_for_organisations_not_of_major_importance() -> None:
    small = {**EHL, "data_subjects_6_months": 50}
    assert assess_registration(RegistrationFacts(**small)).car_date is None


def test_add_months_handles_month_ends() -> None:
    assert _add_months(date(2024, 1, 31), 1) == date(2024, 2, 29)
    assert _add_months(date(2023, 10, 15), 15) == date(2025, 1, 15)
