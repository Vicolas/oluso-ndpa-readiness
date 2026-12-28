"""Retrieval metrics, scored at the level of whole provisions.

A retrieved chunk counts as correct when its unit (section, article or
schedule paragraph) is one of the question's ``relevant`` labels. Positions
are chunk positions, as a user would see them: if three chunks of one schedule
fill ranks 1-3, they take up three of the five places.

* hit@k: 1 if any of the first k chunks is correct, else 0.
* recall@k: share of the relevant units that appear among the first k chunks.
* MRR@k: 1 / rank of the first correct chunk within the first k, else 0.
"""

from __future__ import annotations

from collections.abc import Collection, Sequence

from pydantic import BaseModel, ConfigDict


def hit_at(ranked_units: Sequence[str], relevant: Collection[str], k: int) -> float:
    return 1.0 if any(u in relevant for u in ranked_units[:k]) else 0.0


def recall_at(ranked_units: Sequence[str], relevant: Collection[str], k: int) -> float:
    if not relevant:
        raise ValueError("recall needs at least one relevant unit")
    return len(set(ranked_units[:k]) & set(relevant)) / len(set(relevant))


def reciprocal_rank(ranked_units: Sequence[str], relevant: Collection[str], k: int) -> float:
    for rank, unit in enumerate(ranked_units[:k], start=1):
        if unit in relevant:
            return 1.0 / rank
    return 0.0


class QuestionScore(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    hit: float
    recall: float
    rr: float
    retrieved: tuple[str, ...]  # unit labels of the first k chunks, for the misses table


class GroupScore(BaseModel):
    model_config = ConfigDict(frozen=True)

    n: int
    hit_at_5: float
    recall_at_5: float
    mrr_at_10: float


def score_question(
    qid: str, ranked_units: Sequence[str], relevant: Collection[str], k: int = 5, mrr_k: int = 10
) -> QuestionScore:
    return QuestionScore(
        id=qid,
        hit=hit_at(ranked_units, relevant, k),
        recall=recall_at(ranked_units, relevant, k),
        rr=reciprocal_rank(ranked_units, relevant, mrr_k),
        retrieved=tuple(ranked_units[:k]),
    )


def summarise(scores: Sequence[QuestionScore]) -> GroupScore:
    n = len(scores)
    if n == 0:
        return GroupScore(n=0, hit_at_5=0.0, recall_at_5=0.0, mrr_at_10=0.0)
    return GroupScore(
        n=n,
        hit_at_5=sum(s.hit for s in scores) / n,
        recall_at_5=sum(s.recall for s in scores) / n,
        mrr_at_10=sum(s.rr for s in scores) / n,
    )
