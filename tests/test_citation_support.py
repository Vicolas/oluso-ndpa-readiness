"""Figures in an answer must appear in the law it cites (the M03 live-check failure)."""

from __future__ import annotations

from functools import lru_cache

from oluso.adapters.corpus_files import load_chunks
from oluso.config import load_sources
from oluso.core.citations.support import check_figures, figures


@lru_cache
def chunks() -> dict:
    return {c.chunk_id: c for c in load_chunks(load_sources().processed_path())}


def passages(*ids: str):
    return [chunks()[i] for i in ids]


def test_figures_ignore_citations_provision_numbers_and_years() -> None:
    sentence = (
        "Under section 40 of the NDPA 2023, Article 10(14) and Sch. 7 para. 3, notify within "
        "72 hours and pay N10,000,000 or 2% [NDPA s.40(2)]."
    )
    assert figures(sentence) == {"72", "10000000", "2"}


def test_figure_missing_from_the_cited_provision_is_removed() -> None:
    # U05: the 72-hour rule cited to GAID Sch. 9, which never mentions 72 hours.
    text = "Tell the Commission within 72 hours [GAID Sch. 9]. Keep a record [GAID Sch. 9]."
    result = check_figures(text, passages("gaid-sch-9-01", "ndpa-s-40-01"))
    assert result.removed == ("Tell the Commission within 72 hours [GAID Sch. 9].",)
    assert result.text == "Keep a record [GAID Sch. 9]."


def test_figure_in_the_cited_provision_is_kept() -> None:
    text = "Tell the Commission within 72 hours [NDPA s.40]."
    result = check_figures(text, passages("ndpa-s-40-01"))
    assert result.removed == () and result.text == text


def test_uncited_figure_must_appear_in_some_retrieved_passage() -> None:
    result = check_figures("This takes 999 days. Fine [NDPA s.40].", passages("ndpa-s-40-01"))
    assert result.removed == ("This takes 999 days.",)


def test_paragraphs_are_kept() -> None:
    text = "First point [NDPA s.40].\n\nSecond point [NDPA s.40]."
    assert check_figures(text, passages("ndpa-s-40-01")).text == text


def test_number_words_are_checked_like_digits() -> None:
    # Gap found on the Mac: "seventy-two hours" slipped past the digit-only check.
    text = "Tell the Commission within seventy-two hours [GAID Sch. 9]."
    assert check_figures(text, passages("gaid-sch-9-01")).removed == (text,)
    kept = "Tell the Commission within seventy-two hours [NDPA s.40]."
    assert check_figures(kept, passages("ndpa-s-40-01")).removed == ()


def test_scaled_amounts_match_the_law_written_in_full() -> None:
    # The law writes N10,000,000; an answer may write N10 million.
    text = "The higher maximum is N10 million or 2% of annual gross revenue [NDPA s.48]."
    assert check_figures(text, passages("ndpa-s-48-01")).removed == ()


def test_sub_provision_markers_in_the_law_are_not_figures() -> None:
    # "(3)" in a passage must not let an invented "3 weeks" through.
    passage = chunks()["ndpa-s-40-01"]
    assert "(3)" in passage.text
    text = "Act within 3 weeks [NDPA s.40]."
    assert check_figures(text, [passage]).removed == (text,)


def test_a_lone_one_is_not_a_figure() -> None:
    assert figures("No one may process data without one of these bases.") == set()


def test_typographic_hyphens_and_spaces_are_read() -> None:
    # Second live run: correct sentences removed because models write U+2011 and U+202F.
    from oluso.core.citations.typography import plain

    assert plain("seventy\u2011two (72) hours") == "seventy-two (72) hours"
    assert plain("N100\u202f000 and N1\u00a0000\u00a0000") == "N100000 and N1000000"
    assert plain("[NDPA s.31(2)\u2013(3)]") == "[NDPA s.31(2)-(3)]"
    assert plain("a pause \u2014 here") == "a pause \u2014 here"
    text = plain("Tell the Commission within seventy\u2011two (72) hours [NDPA s.40].")
    assert check_figures(text, passages("ndpa-s-40-01")).removed == ()
    fee = plain("The fee is N100\u202f000 [GAID Sch. 7 para. 3].")
    assert check_figures(fee, passages("gaid-sch-7-para-3-01")).removed == ()


def test_figure_is_checked_against_the_cited_sub_provision() -> None:
    # Found on the Mac (local model): "72 hours [NDPA s.40(1)]" passed because 72 is in
    # s.40(2); "under 13 [NDPA s.31(1)]" passed because 13 is in s.31(5).
    from oluso.adapters.corpus_files import load_units
    from oluso.core.citations.resolve import CorpusIndex

    corpus = CorpusIndex(load_units(load_sources().processed_path()))
    text = (
        "The processor must notify within 72 hours [NDPA s.40(1)]. "
        "Parents consent for children under 13 [NDPA s.31(1)]. "
        "The Commission must be told within 72 hours [NDPA s.40(2)]. "
        "Rules for children of 13 and above are left to regulations [NDPA s.31(5)]."
    )
    result = check_figures(text, passages("ndpa-s-40-01", "ndpa-s-31-01"), corpus)
    assert result.removed == (
        "The processor must notify within 72 hours [NDPA s.40(1)].",
        "Parents consent for children under 13 [NDPA s.31(1)].",
    )
