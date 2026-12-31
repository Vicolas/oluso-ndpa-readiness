"""Free text loses common personal identifiers before it can reach an LLM (brief Section 4.2)."""

from __future__ import annotations

import pytest

from oluso.core.privacy.redaction import redact


@pytest.mark.parametrize(
    ("text", "kind"),
    [
        ("write to ada.obi+shop@example.com.ng today", "email address"),
        ("call +234 803 123 4567", "phone number"),
        ("call 2348031234567", "phone number"),
        ("call 0803-123-4567", "phone number"),
        ("call 09012345678", "phone number"),
        ("my NIN is 12345678901", "NIN/BVN-like number"),
        ("card 4111 1111 1111 1111 expires", "card-like number"),
        ("card 4111-1111-1111-1111", "card-like number"),
    ],
)
def test_each_identifier_is_removed(text: str, kind: str) -> None:
    result = redact(text)
    assert result.removed == {kind: 1}
    assert "REMOVED]" in result.text
    assert "@" not in result.text
    assert sum(ch.isdigit() for ch in result.text) == 0


def test_legal_text_and_figures_are_left_alone() -> None:
    text = (
        "GAID Art. 10(14) and Sch. 7 para. 1(1)(c): 2,500 to 9,999 data subjects, "
        "N200,000 fee, due 31 March 2027, 10000 records."
    )
    result = redact(text)
    assert result.text == text
    assert not result.changed
    assert result.summary() == "Nothing was removed."


def test_summary_counts_and_lists_kinds() -> None:
    result = redact("a@b.ng, c@d.ng, 08031234567")
    assert result.removed == {"email address": 2, "phone number": 1}
    assert result.summary() == (
        "Removed 2 email addresses and 1 phone number before sending your text to the AI provider."
    )


def test_placeholders_keep_the_sentence_readable() -> None:
    assert redact("Email ada@shop.ng now").text == "Email [EMAIL REMOVED] now"
