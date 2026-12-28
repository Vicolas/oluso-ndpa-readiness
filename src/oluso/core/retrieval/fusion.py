"""Reciprocal Rank Fusion: merge ranked lists without comparing their scores.

BM25 scores and cosine similarities are on different scales, so adding them
needs tuning weights. RRF uses only positions: each list gives an item
``1 / (k + rank)``, and the totals decide the order (Cormack, Clarke and
Buettcher, SIGIR 2009). ``k = 60`` is the value from that paper; it keeps one
list's top hit from outweighing broad agreement between lists.
"""

from __future__ import annotations

from collections.abc import Sequence

RRF_K = 60


def reciprocal_rank_fusion(
    rankings: Sequence[Sequence[str]], k: int = RRF_K
) -> list[tuple[str, float]]:
    """Fuse ranked id lists (best first) into one list of (id, score), best first.

    Ties are broken by the best rank the item reached in any list, then by id,
    so the result is fully deterministic.
    """
    if k < 1:
        raise ValueError("k must be at least 1")
    scores: dict[str, float] = {}
    best_rank: dict[str, int] = {}
    for ranking in rankings:
        seen: set[str] = set()
        for rank, item in enumerate(ranking, start=1):
            if item in seen:
                continue  # a list should not vote twice for the same item
            seen.add(item)
            scores[item] = scores.get(item, 0.0) + 1.0 / (k + rank)
            best_rank[item] = min(best_rank.get(item, rank), rank)
    return sorted(scores.items(), key=lambda kv: (-kv[1], best_rank[kv[0]], kv[0]))
