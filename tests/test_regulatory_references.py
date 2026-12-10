"""Every encoded regulatory rule proves its source against the corpus (brief item 10).

One test per entry in src/oluso/core/knowledge/regulatory_references.yaml. If the
corpus wording changes, the matching test fails and names the missing terms.

Each entry carries two separate checks:
* ``test_passed``: the machine check. ``make inspect-corpus`` writes it; the tests
  below fail if the stored value disagrees with a fresh check.
* ``human_reviewed``: the project owner's check against the printed PDF. No test or
  script ever sets it.
The rules engine (M4) may rely on an entry only when both are true.
"""

from __future__ import annotations

import pytest

from oluso.adapters.corpus_files import load_units
from oluso.config import load_deadlines, load_sources
from oluso.core.citations.resolve import CorpusIndex
from oluso.core.knowledge.references import (
    ItemCount,
    ReferenceEntry,
    UnconfirmedReferenceError,
    check_reference,
    load_reference_register,
    normalise_for_match,
)

REGISTER = load_reference_register()
INDEX = CorpusIndex(load_units(load_sources().processed_path()))


@pytest.mark.parametrize("entry", REGISTER.references, ids=lambda e: e.id)
def test_reference_is_confirmed_by_corpus(entry: ReferenceEntry) -> None:
    result = check_reference(entry, INDEX)
    assert result.found, f"{entry.ref} does not exist in the corpus"
    assert not result.missing_terms, f"{entry.ref} lacks {result.missing_terms}"
    assert result.items_found == result.items_expected, (
        f"{entry.ref}: expected {result.items_expected} items, found {result.items_found}"
    )


@pytest.mark.parametrize("entry", REGISTER.references, ids=lambda e: e.id)
def test_stored_test_passed_matches_a_fresh_check(entry: ReferenceEntry) -> None:
    assert entry.test_passed == check_reference(entry, INDEX).passed, (
        f"{entry.id}: test_passed is stale; run `make inspect-corpus`"
    )


def test_register_covers_brief_section_5() -> None:
    refs = {e.ref for e in REGISTER.references}
    must_cover = {
        "GAID Art. 7(c)",
        *(f"GAID Art. 8({n})" for n in range(1, 6)),
        *(f"GAID Art. 9({n})" for n in range(1, 8)),
        *(f"GAID Art. 10({n})" for n in range(6, 15)),
        "GAID Art. 13(4)",
        "GAID Sch. 7 para. 1(1)(a)",
        "GAID Sch. 7 para. 1(1)(b)",
        "GAID Sch. 7 para. 1(1)(c)",
        "GAID Sch. 7 para. 2(2)",
        "GAID Sch. 7 para. 2(3)",
        "GAID Sch. 7 para. 2(4)",
        "GAID Sch. 7 para. 7(1)",
        "NDPA s.33",
    }
    assert must_cover <= refs, sorted(must_cover - refs)


def test_ehl_band_b_stays_unconfirmed() -> None:
    # The printed band is "5,000-2,500" (reversed). M4 must caveat this fee, never
    # present it as certain; see the entry's note and docs/regulatory-notes.md.
    entry = REGISTER.get("REF-CAR-FEE-EHL-B")
    assert entry.test_passed and not entry.human_reviewed
    assert "5,000-2,500" in entry.note and "confirm with the NDPC or your DPCO" in entry.note


@pytest.mark.parametrize("ref_id", ["REF-CAR-FEE-UHL", "REF-CAR-FEE-EHL-A", "REF-CAR-FEE-EHL-C"])
def test_confirmed_schedule_10_fees_are_usable(ref_id: str) -> None:
    assert REGISTER.usable(ref_id).test_passed


def test_schedule_10_terms_tie_each_band_to_its_fee() -> None:
    # Extraction places each fee after the band's opening words, so a term such as
    # "B – 25,000-49,999 750,000" fails if a fee moves to another band.
    swapped = REGISTER.get("REF-CAR-FEE-UHL").model_copy(
        update={"terms": ["B – 25,000-49,999 1,000,000 data subjects"]}
    )
    assert not check_reference(swapped, INDEX).passed


def test_car_deadline_points_at_its_register_entry() -> None:
    car = load_deadlines().car_deadline
    entry = REGISTER.get(car.reference_id)
    assert str(entry.legal_ref) == car.source
    assert entry.test_passed


def test_only_entries_with_both_checks_are_usable() -> None:
    def entry(test_passed: bool, human_reviewed: bool) -> ReferenceEntry:
        return ReferenceEntry(
            id="REF-X",
            ref="GAID Art. 1",
            claim="x",
            terms=["x"],
            test_passed=test_passed,
            human_reviewed=human_reviewed,
        )

    assert entry(True, True).usable
    assert not entry(True, False).usable
    assert not entry(False, True).usable


def test_register_refuses_unconfirmed_entries() -> None:
    unconfirmed = next(e for e in REGISTER.references if not e.usable)
    with pytest.raises(UnconfirmedReferenceError, match=unconfirmed.id):
        REGISTER.usable(unconfirmed.id)


# ---- The checker itself must be able to fail ---------------------------------- #


def test_checker_reports_missing_term() -> None:
    entry = ReferenceEntry(
        id="REF-NEGATIVE-TERM",
        ref="GAID Art. 7(c)",
        claim="x",
        terms=["30th of May"],
        test_passed=True,
    )
    assert check_reference(entry, INDEX).missing_terms == ["30th of May"]


def test_checker_reports_wrong_item_count() -> None:
    entry = ReferenceEntry(
        id="REF-NEGATIVE-COUNT",
        ref="GAID Sch. 7 para. 1(1)(c)",
        claim="x",
        terms=["Aviation"],
        items=ItemCount(kind="roman", count=12),
        test_passed=True,
    )
    result = check_reference(entry, INDEX)
    assert (result.items_found, result.passed) == (13, False)


def test_checker_reports_nonexistent_reference() -> None:
    entry = ReferenceEntry(
        id="REF-NEGATIVE-REF", ref="GAID Art. 10(15)", claim="x", terms=["x"], test_passed=True
    )
    assert check_reference(entry, INDEX).found is False


def test_human_review_defaults_to_false() -> None:
    entry = ReferenceEntry(id="REF-X", ref="GAID Art. 1", claim="x", terms=["x"], test_passed=True)
    assert entry.human_reviewed is False


def test_matching_ignores_only_presentation() -> None:
    assert normalise_for_match("Ultra-High Level – UHL") == normalise_for_match(
        "ultra-high  level - UHL"
    )
    assert normalise_for_match("Data Subject’s") == normalise_for_match("data subject's")
    assert normalise_for_match("31st") != normalise_for_match("30th")
