"""The disclaimer wording is fixed by the brief (Section 4.1); pin it exactly."""

from __future__ import annotations

from datetime import date

from oluso.core.disclaimer import DRAFT_MARKER, disclaimer_text, format_corpus_date
from oluso.core.models import Branding

EXPECTED = (
    "Olùṣọ́ is a portfolio project. It is not legal advice and not a licensed Data "
    "Protection Compliance Organisation (DPCO). Outputs are drafts for review by a "
    "qualified professional or a licensed DPCO. Regulatory content is based on the "
    "NDPA 2023 and GAID 2025 as at 8 December 2026; verify against current NDPC "
    "publications."
)


def test_disclaimer_matches_brief_exactly() -> None:
    assert disclaimer_text(date(2026, 12, 8)) == EXPECTED


def test_corpus_date_format() -> None:
    assert format_corpus_date(date(2027, 3, 1)) == "1 March 2027"


def test_partner_line_is_appended_not_substituted() -> None:
    branding = Branding(firm_name="Example DPCO Ltd", custom_disclaimer="Preview for discussion.")
    text = disclaimer_text(date(2026, 12, 8), branding)
    assert text.startswith(EXPECTED)
    assert text.endswith("Preview for discussion.")


def test_draft_marker() -> None:
    assert DRAFT_MARKER == "DRAFT — FOR REVIEW"
