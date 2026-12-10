"""Display corrections apply to the reader only and stay anchored to the corpus."""

from __future__ import annotations

import pytest

from oluso.adapters.corpus_files import load_units
from oluso.config import load_sources
from oluso.core.knowledge.display import (
    DisplayCorrection,
    DisplayCorrections,
    display_text,
    load_display_corrections,
)
from oluso.core.knowledge.references import load_reference_register

UNITS = {u.unit_id: u for u in load_units(load_sources().processed_path())}
CORRECTIONS = load_display_corrections().corrections


@pytest.mark.parametrize("correction", CORRECTIONS, ids=lambda c: c.unit_id)
def test_correction_matches_its_unit_exactly_once(correction: DisplayCorrection) -> None:
    assert UNITS[correction.unit_id].text.count(correction.find) == 1


@pytest.mark.parametrize("correction", CORRECTIONS, ids=lambda c: c.unit_id)
def test_correction_points_at_a_reviewed_register_entry(correction: DisplayCorrection) -> None:
    assert load_reference_register().get(correction.reference).usable


def test_gaid_issue_date_reads_naturally() -> None:
    shown = display_text("gaid-closing", UNITS["gaid-closing"].text)
    assert shown.startswith("Issued under my hand this 20th day of March, 2025")
    assert "National Commissioner/CEO" in shown


def test_corpus_text_itself_is_unchanged() -> None:
    # The reference tests and citations rely on the extracted text.
    assert UNITS["gaid-closing"].text.startswith("20th Issued under my hand")


def test_other_units_pass_through() -> None:
    assert display_text("gaid-art-1", "some text") == "some text"


def test_a_stale_correction_fails_loudly() -> None:
    stale = DisplayCorrections(
        corrections=[
            DisplayCorrection(
                unit_id="u", find="old wording", replace="x", reason="x", reference="REF-X"
            )
        ]
    )
    with pytest.raises(ValueError, match="does not match"):
        display_text("u", "new wording", stale)
