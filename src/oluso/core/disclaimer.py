"""The standard disclaimer and draft marker (brief Section 4.1).

The wording lives here, in one place, so the home page, every page footer and
every generated document print the same text. Tests pin the exact wording.
"""

from __future__ import annotations

from datetime import date

from oluso.core.models import Branding

DISCLAIMER_TEMPLATE = (
    "Olùṣọ́ is a portfolio project. It is not legal advice and not a licensed "
    "Data Protection Compliance Organisation (DPCO). Outputs are drafts for review "
    "by a qualified professional or a licensed DPCO. Regulatory content is based on "
    "the NDPA 2023 and GAID 2025 as at {corpus_date}; verify against current NDPC "
    "publications."
)

DRAFT_MARKER = "DRAFT — FOR REVIEW"


def format_corpus_date(corpus_date: date) -> str:
    """Format like "8 December 2026": unambiguous for UK and Nigerian readers."""
    return f"{corpus_date.day} {corpus_date:%B %Y}"


def disclaimer_text(corpus_date: date, branding: Branding | None = None) -> str:
    """Return the standard disclaimer, plus a partner's extra line if one is set.

    A partner's custom line is appended, never substituted, so the standard
    disclaimer always appears.
    """
    text = DISCLAIMER_TEMPLATE.format(corpus_date=format_corpus_date(corpus_date))
    if branding is not None and branding.custom_disclaimer:
        text = f"{text} {branding.custom_disclaimer.strip()}"
    return text
