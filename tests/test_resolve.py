"""Resolving references to exact sub-provision text, on made-up units."""

from __future__ import annotations

from oluso.core.citations.refs import parse_ref
from oluso.core.citations.resolve import CorpusIndex, child_markers, resolve_text
from oluso.core.models import CorpusUnit

ARTICLE = CorpusUnit(
    unit_id="gaid-art-8",
    instrument="GAID",
    section_or_article="Art. 8",
    title="Test",
    page=15,
    page_end=16,
    text="\n".join(
        [
            "(1) First sub-article.",
            "(2) Second, with a list:",
            "a) alpha",
            "b) bravo",
            "h) hotel",
            "i) india, a letter that looks roman",
            "(3) Third, with a roman list:",
            "(a) the sectors are:",
            "i. Aviation;",
            "ii. Communication;",
            "iii. Education",
            "(b) after the list",
        ]
    ),
    line_pages=(15, 15, 15, 15, 16, 16, 16, 16, 16, 16, 16, 16),
    corpus_version="test",
)
INDEX = CorpusIndex([ARTICLE])


def test_numbered_provision_ends_at_next_number() -> None:
    text = resolve_text(ARTICLE, ("2",))
    assert text is not None
    assert text.startswith("(2) Second")
    assert text.endswith("i) india, a letter that looks roman")
    assert "(3)" not in text


def test_letter_ends_at_its_successor_not_at_roman_looking_letter() -> None:
    assert resolve_text(ARTICLE, ("2", "h")) == "h) hotel"
    assert resolve_text(ARTICLE, ("2", "i")) == "i) india, a letter that looks roman"


def test_nested_path_and_roman_items() -> None:
    text = resolve_text(ARTICLE, ("3", "a"))
    assert text == "(a) the sectors are:\ni. Aviation;\nii. Communication;\niii. Education"
    assert child_markers(ARTICLE, ("3", "a"), "roman") == ["i", "ii", "iii"]


def test_missing_provision_resolves_to_none() -> None:
    assert resolve_text(ARTICLE, ("9",)) is None
    assert resolve_text(ARTICLE, ("2", "z")) is None
    assert parse_ref("GAID Art. 8(9)") not in INDEX
    assert parse_ref("GAID Art. 99") not in INDEX


def test_index_returns_page_of_the_subprovision() -> None:
    found = INDEX.resolve(parse_ref("GAID Art. 8(3)"))
    assert found is not None
    assert found.page == 16
    whole = INDEX.resolve(parse_ref("GAID Art. 8"))
    assert whole is not None and whole.text == ARTICLE.text
