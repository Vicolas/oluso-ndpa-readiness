"""Registration check for any front end: the classifier plus the CAR date that applies.

The classifier (core) knows the rules; deadlines live in ``config/deadlines.yaml``
because the NDPC can move them by notice (brief Section 5.3). This service joins
the two and works out when an organisation's first CAR is due:

- established before 12 June 2023: the configured deadline (31 March each year);
- established after 12 June 2023: 15 months after establishment, then annually
  (GAID Art. 10(8)), shown with the configured annual deadline for later years.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from oluso.config import load_deadlines
from oluso.core.classification.models import Classification, Decision, RegistrationFacts
from oluso.core.classification.rules import classify
from oluso.core.knowledge.references import load_reference_register

ACT_COMMENCED = date(2023, 6, 12)  # GAID Art. 10(7)-(8): "the 12th day of June, 2023"
FIRST_CAR_MONTHS = 15


@dataclass(frozen=True)
class CarDate:
    due: date
    rule: str
    refs: tuple[str, ...]
    confirmed: bool  # False if any source is not yet human-reviewed
    extended_by_notice: str | None = None
    assumption: str | None = None  # what was assumed because a fact was missing


@dataclass(frozen=True)
class RegistrationOutcome:
    classification: Classification
    car_date: CarDate | None  # None when no CAR is due (or none can be decided)


def _add_months(start: date, months: int) -> date:
    year, month = divmod(start.month - 1 + months, 12)
    year, month = start.year + year, month + 1
    for day in (start.day, 30, 29, 28):  # the 31st of a short month falls back
        try:
            return date(year, month, day)
        except ValueError:
            continue
    raise ValueError(f"cannot add {months} months to {start}")


def assess_registration(
    facts: RegistrationFacts, established_on: date | None = None
) -> RegistrationOutcome:
    classification = classify(facts)
    if classification.files_car is Decision.NO:
        return RegistrationOutcome(classification, None)
    register = load_reference_register()
    deadline = load_deadlines().car_deadline
    if established_on is not None and established_on > ACT_COMMENCED:
        refs = ("REF-CAR-ESTABLISHED-AFTER",)
        car = CarDate(
            due=_add_months(established_on, FIRST_CAR_MONTHS),
            rule="First CAR within 15 months of establishment, then every year.",
            refs=refs,
            confirmed=all(register.get(r).usable for r in refs),
        )
    else:
        refs = (deadline.reference_id, "REF-CAR-ESTABLISHED-BEFORE")
        car = CarDate(
            due=deadline.due,
            rule=f"CAR due by {deadline.due:%-d %B %Y} ({deadline.source}).",
            refs=refs,
            confirmed=all(register.get(r).usable for r in refs),
            extended_by_notice=deadline.extended_by_notice,
            assumption=None
            if established_on is not None
            else (
                "The founding date was not given, so this assumes the organisation was set up "
                "before 12 June 2023. One set up after that date files its first CAR within "
                "15 months of being set up."
            ),
        )
    return RegistrationOutcome(classification, car)
