"""How Ask the Law chooses its passages (core/retrieval/selection.py, ADR 0014)."""

from __future__ import annotations

from functools import lru_cache

from oluso.adapters.corpus_files import load_chunks
from oluso.config import load_sources
from oluso.core.models import Chunk
from oluso.core.retrieval.selection import select_passages


@lru_cache
def chunks_by_id() -> dict:
    return {c.chunk_id: c for c in load_chunks(load_sources().processed_path())}


def chunks(*ids: str) -> list[Chunk]:
    return [chunks_by_id()[i] for i in ids]


def test_one_passage_per_provision_and_the_budget_holds() -> None:
    question = chunks("ndpa-s-24-01", "ndpa-s-25-01", "ndpa-s-30-01")
    issue = chunks("ndpa-s-25-01", "ndpa-s-24-01", "ndpa-s-39-01")
    chosen = select_passages([question, issue], budget=3)
    assert [c.chunk_id for c in chosen] == ["ndpa-s-24-01", "ndpa-s-25-01", "ndpa-s-30-01"]


def test_a_named_provision_comes_first() -> None:
    question = chunks("ndpa-s-24-01", "ndpa-s-25-01", "ndpa-s-40-01")
    chosen = select_passages([question], budget=2, named=["NDPA s.40"])
    assert chosen[0].chunk_id == "ndpa-s-40-01"
    assert len(chosen) == 2


def test_the_question_and_each_issue_have_one_vote() -> None:
    # Three rewrites used to outvote the question three to one. Now an issue whose
    # queries all agree still counts once, so the question's best match keeps its place.
    question = chunks("gaid-sch-7-para-3-01", "ndpa-s-24-01")
    one_issue = chunks("ndpa-s-24-01", "ndpa-s-29-01")
    chosen = select_passages([question, one_issue], budget=2)
    assert "gaid-sch-7-para-3-01" in {c.chunk_id for c in chosen}
