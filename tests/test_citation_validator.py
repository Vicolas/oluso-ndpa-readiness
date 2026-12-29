"""Citations in answers are checked against the corpus and against what was retrieved.

Uses the real processed corpus, so a check is only "verified" when the law really
contains the cited words.
"""

from __future__ import annotations

from functools import lru_cache

from oluso.adapters.corpus_files import load_chunks, load_units
from oluso.config import load_sources
from oluso.core.citations.resolve import CorpusIndex
from oluso.core.citations.validator import validate_citations
from oluso.core.models import Chunk


@lru_cache
def corpus() -> CorpusIndex:
    return CorpusIndex(load_units(load_sources().processed_path()))


@lru_cache
def chunk(chunk_id: str) -> Chunk:
    return next(c for c in load_chunks(load_sources().processed_path()) if c.chunk_id == chunk_id)


# GAID Art. 10 has two chunks: (14) is in the second, (2) in the first.
ART10_LATE = "gaid-art-10-02"
ART10_EARLY = "gaid-art-10-01"
S24 = "ndpa-s-24-01"


def check(text: str, *chunk_ids: str):
    return validate_citations(text, [chunk(c) for c in chunk_ids], corpus())


def test_retrieved_provision_and_visible_sub_provision_are_verified() -> None:
    result = check("UHL and EHL file through a DPCO [GAID Art. 10(14)].", ART10_LATE)
    assert result.text == "UHL and EHL file through a DPCO [GAID Art. 10(14)]."
    assert [str(r) for r in result.cited] == ["GAID Art. 10(14)"]
    assert result.flagged == []


def test_whole_provision_citation_is_verified() -> None:
    result = check("Processing must be fair [NDPA s.24].", S24)
    assert [c.status for c in result.checks] == ["verified"]


def test_lenient_spelling_is_rewritten_canonically() -> None:
    result = check("Fair processing [ndpa s 24].", S24)
    assert result.text == "Fair processing [NDPA s.24]."


def test_provision_not_retrieved_is_removed() -> None:
    result = check("Breaches must be notified [NDPA s.40].", S24)
    assert result.text == "Breaches must be notified."
    assert result.checks[0].status == "removed"
    assert "not among the passages retrieved" in result.checks[0].reason


def test_provision_not_in_corpus_is_removed() -> None:
    result = check("Something [NDPA s.99].", S24)
    assert result.text == "Something."
    assert result.checks[0].reason == "not in the corpus"


def test_garbage_reference_is_removed() -> None:
    result = check("Something [GAID Part Nine].", S24)
    assert result.text == "Something."
    assert result.checks[0].reason == "not a valid NDPA or GAID reference"


def test_sub_provision_outside_the_retrieved_passage_is_narrowed() -> None:
    # (14) exists, but only the chunk holding (2) was retrieved: the model never saw (14).
    result = check("File through a DPCO [GAID Art. 10(14)].", ART10_EARLY)
    assert result.text == "File through a DPCO [GAID Art. 10]."
    assert result.checks[0].status == "narrowed"


def test_sub_provision_that_does_not_exist_is_narrowed() -> None:
    result = check("Fair [NDPA s.24(1)(z)].", S24)
    assert result.text == "Fair [NDPA s.24]."
    assert "does not exist" in result.checks[0].reason


def test_bracket_with_several_references_keeps_the_good_ones() -> None:
    result = check("Two rules [NDPA s.24; s.40; GAID Art. 10(14)].", S24, ART10_LATE)
    assert result.text == "Two rules [NDPA s.24; GAID Art. 10(14)]."
    assert [c.status for c in result.checks] == ["verified", "removed", "verified"]


def test_text_without_citations_has_nothing_cited() -> None:
    result = check("No brackets here.", S24)
    assert result.cited == [] and result.checks == ()


def test_grouped_citations_are_expanded_not_removed() -> None:
    # Forms the live run produced: ranges, letter ranges and comma siblings.
    result = check("Rules [NDPA s.40(2), (3)].", "ndpa-s-40-01")
    assert result.text == "Rules [NDPA s.40(2); NDPA s.40(3)]."
    assert all(c.status != "removed" for c in result.checks)


def test_range_expands_into_single_references() -> None:
    result = check("Rules [NDPA s.24(1)(a)-(c)].", S24)
    assert result.text == "Rules [NDPA s.24(1)(a); NDPA s.24(1)(b); NDPA s.24(1)(c)]."


def test_reference_that_skips_a_level_is_not_verified_as_the_first_match() -> None:
    # Found on the Mac: "[NDPA s.34(b)]" was shown as verified. The Act has s.34(1)(b) and
    # s.34(2)(b) but no s.34(b); with two matches, the whole section is cited.
    result = check("A copy of your data [NDPA s.34(b)].", "ndpa-s-34-01", "ndpa-s-34-02")
    assert result.text == "A copy of your data [NDPA s.34]."
    assert result.checks[0].status == "narrowed"
    assert "more than one" in result.checks[0].reason


def test_reference_that_skips_a_level_with_one_match_is_cited_in_full() -> None:
    # An exact path is left alone; "s.31(a)" has one possible full form, s.31(4)(a).
    result = check("Filing with the Commission [GAID Art. 10(14)].", ART10_LATE)
    assert result.checks[0].status == "verified"  # exact path: unchanged
    nested = check("Parental consent [NDPA s.31(a)].", "ndpa-s-31-01")
    assert nested.text == "Parental consent [NDPA s.31(4)(a)]."
    assert nested.checks[0].status == "narrowed"
    assert "cited in full as NDPA s.31(4)(a)" in nested.checks[0].reason
