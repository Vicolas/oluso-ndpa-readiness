"""Pure retrieval logic: filters, rank fusion, tokenising, the reference boost, metrics."""

from __future__ import annotations

import math

import pytest
from pydantic import ValidationError

from oluso.adapters.fake_embedder import FakeEmbedder
from oluso.core.interfaces import Embedder
from oluso.core.models import Chunk
from oluso.core.retrieval.fusion import reciprocal_rank_fusion
from oluso.core.retrieval.metrics import (
    hit_at,
    recall_at,
    reciprocal_rank,
    score_question,
    summarise,
)
from oluso.core.retrieval.models import RetrievalFilters, unit_label
from oluso.core.retrieval.query_refs import boost_named, refs_in_query
from oluso.core.retrieval.split import split_for_embedding
from oluso.core.retrieval.text import tokenize


def chunk(instrument: str, unit: str, unit_id: str = "u") -> Chunk:
    return Chunk(
        chunk_id=f"{unit_id}-01",
        unit_id=unit_id,
        instrument=instrument,  # type: ignore[arg-type]
        section_or_article=unit,
        page=1,
        page_end=1,
        text="x",
        corpus_version="test",
    )


# --------------------------------------------------------------------------- #
# Filters
# --------------------------------------------------------------------------- #


def test_filters_match_instrument_range_and_ids() -> None:
    art9 = chunk("GAID", "Art. 9", "gaid-art-9")
    sch7 = chunk("GAID", "Sch. 7 para. 3", "gaid-sch-7-para-3")
    s9 = chunk("NDPA", "s.9", "ndpa-s-9")

    assert RetrievalFilters().matches(s9)
    assert RetrievalFilters(instrument="GAID").matches(art9)
    assert not RetrievalFilters(instrument="GAID").matches(s9)

    articles = RetrievalFilters(instrument="GAID", numbers=(8, 10))
    assert articles.matches(art9)
    assert not articles.matches(sch7)  # schedules never match a number range
    assert not articles.matches(s9)

    assert RetrievalFilters(unit_ids=frozenset({"ndpa-s-9"})).matches(s9)
    assert not RetrievalFilters(unit_ids=frozenset({"ndpa-s-9"})).matches(art9)


def test_filters_reject_bad_input() -> None:
    with pytest.raises(ValidationError):
        RetrievalFilters(numbers=(8, 10))  # sections or articles?
    with pytest.raises(ValidationError):
        RetrievalFilters(instrument="GAID", numbers=(10, 8))
    with pytest.raises(ValidationError):
        RetrievalFilters(instrumnet="GAID")  # type: ignore[call-arg]  # misspelt key


def test_unit_label_is_canonical() -> None:
    assert unit_label(chunk("GAID", "Sch. 7 para. 3")) == "GAID Sch. 7 para. 3"
    assert unit_label(chunk("NDPA", "s.40")) == "NDPA s.40"


# --------------------------------------------------------------------------- #
# Reciprocal Rank Fusion
# --------------------------------------------------------------------------- #


def test_rrf_rewards_agreement_between_lists() -> None:
    fused = reciprocal_rank_fusion([["a", "b", "c"], ["b", "c", "a"]], k=60)
    assert [item for item, _ in fused] == ["b", "a", "c"]
    score_b = dict(fused)["b"]
    assert math.isclose(score_b, 1 / 62 + 1 / 61)


def test_rrf_items_in_one_list_only_and_deterministic_ties() -> None:
    fused = reciprocal_rank_fusion([["a", "x"], ["b", "y"]])
    # a and b tie on score and best rank, so ids decide; x and y likewise.
    assert [item for item, _ in fused] == ["a", "b", "x", "y"]


def test_rrf_ignores_duplicates_within_a_list() -> None:
    assert dict(reciprocal_rank_fusion([["a", "a", "b"]]))["a"] == pytest.approx(1 / 61)
    with pytest.raises(ValueError):
        reciprocal_rank_fusion([["a"]], k=0)


# --------------------------------------------------------------------------- #
# Tokenising
# --------------------------------------------------------------------------- #


def test_tokenize_basic_rules() -> None:
    assert tokenize("The Data Protection Officer’s duties") == [
        "data",
        "protection",
        "officer",
        "s",
        "duties",
    ]
    assert tokenize("a fine of N10,000,000") == ["fine", "n", "10000000"]


def test_tokenize_keeps_subprovision_numbers_whole_too() -> None:
    tokens = tokenize("GAID Art. 10(14) requires a DPCO")
    assert {"10", "14", "10(14)", "dpco", "art", "gaid"} <= set(tokens)


def test_tokenize_separates_the_printed_stray_letter_in_s43() -> None:
    assert "42" in tokenize("under section ż42 of this Act")


# --------------------------------------------------------------------------- #
# Reference boost
# --------------------------------------------------------------------------- #


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("What does section 40 of the NDPA require?", ["NDPA s.40"]),
        ("What does Article 19 of the GAID cover?", ["GAID Art. 19"]),
        ("What does GAID Art. 33 require?", ["GAID Art. 33"]),
        ("Explain s.32 and Article 11", ["NDPA s.32", "GAID Art. 11"]),
        ("Schedule 7 paragraph 3 fees", ["GAID Sch. 7 para. 3"]),
        ("What is in Schedule 10?", ["GAID Sch. 10"]),
        ("section 44(6) exemption", ["NDPA s.44"]),
        ("Do I need to register with the NDPC?", []),
        ("Our servers are hosted in Europe", []),  # "s" at a word's end is not "s."
    ],
)
def test_refs_in_query(query: str, expected: list[str]) -> None:
    assert [str(r) for r in refs_in_query(query)] == expected


def test_boost_moves_best_chunk_of_named_unit_first() -> None:
    unit_of = {"s40-01": "NDPA s.40", "s40-02": "NDPA s.40", "a33-01": "GAID Art. 33", "z": "Z"}
    ranking = ["a33-01", "z", "s40-02", "s40-01"]
    assert boost_named(ranking, ["NDPA s.40"], unit_of) == ["s40-02", "a33-01", "z", "s40-01"]


def test_boost_pulls_in_a_named_unit_neither_search_found() -> None:
    unit_of = {"s40-01": "NDPA s.40", "s40-02": "NDPA s.40", "z": "Z"}
    assert boost_named(["z"], ["NDPA s.40"], unit_of) == ["s40-01", "z"]
    assert boost_named(["z"], ["NDPA s.99"], unit_of) == ["z"]  # unknown unit: no change


# --------------------------------------------------------------------------- #
# Metrics
# --------------------------------------------------------------------------- #


def test_metrics_at_unit_level() -> None:
    ranked = ["A", "B", "A", "C", "D", "E"]
    assert hit_at(ranked, {"C"}, 5) == 1.0
    assert hit_at(ranked, {"E"}, 5) == 0.0
    assert recall_at(ranked, {"A", "E"}, 5) == 0.5
    assert reciprocal_rank(ranked, {"C", "D"}, 10) == 0.25
    assert reciprocal_rank(ranked, {"Z"}, 10) == 0.0
    with pytest.raises(ValueError):
        recall_at(ranked, set(), 5)


def test_score_and_summarise() -> None:
    first = score_question("G1", ["A", "B"], {"A"})
    miss = score_question("G2", ["B", "C"], {"A"})
    summary = summarise([first, miss])
    assert (summary.n, summary.hit_at_5, summary.recall_at_5, summary.mrr_at_10) == (
        2,
        0.5,
        0.5,
        0.5,
    )
    assert miss.retrieved == ("B", "C")
    assert summarise([]).n == 0


# --------------------------------------------------------------------------- #
# The fake embedder
# --------------------------------------------------------------------------- #


def test_fake_embedder_fits_the_port_and_is_deterministic() -> None:
    embedder = FakeEmbedder(dim=32)
    assert isinstance(embedder, Embedder)
    docs = embedder.embed_documents(["data breach notification", "fees for registration"])
    query = embedder.embed_query("breach notification")
    assert all(len(v) == 32 for v in [*docs, query])
    assert math.isclose(sum(x * x for x in query), 1.0)
    similarity = [sum(a * b for a, b in zip(query, d, strict=True)) for d in docs]
    assert similarity[0] > similarity[1]
    assert FakeEmbedder(dim=32).embed_query("breach notification") == query


# --------------------------------------------------------------------------- #
# Splitting long chunks for embedding
# --------------------------------------------------------------------------- #


def _at_most(words: int):
    return lambda text: len(text.split()) <= words


def test_split_leaves_short_text_alone() -> None:
    assert split_for_embedding("Heading\nshort", _at_most(5)) == ["Heading\nshort"]


def test_split_breaks_at_lines_and_repeats_the_heading() -> None:
    parts = split_for_embedding("H\na b\nc d\ne f", _at_most(5))
    assert parts == ["H\na b\nc d", "H\ne f"]


def test_split_falls_back_to_sentences_then_words() -> None:
    assert split_for_embedding("H\na b. c d.", _at_most(3)) == ["H\na b.", "H\nc d."]
    assert split_for_embedding("H\na b c d", _at_most(3)) == ["H\na b", "H\nc d"]
    with pytest.raises(ValueError, match="too long"):
        split_for_embedding("H\nabc", lambda text: len(text) < 4)
