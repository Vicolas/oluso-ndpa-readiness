"""Choose the passages Ask the Law shows the model.

The first full live run lost key provisions between search and answer: the right
provision was found, then pushed out of a six-passage shortlist (docs/evaluation.md,
"Why answers missed the law"). Two changes came out of replaying that night's queries
offline (``scripts/replay_search.py``):

- **More passages** (10, was 6): the largest gain by far.
- **One vote per issue**: the question's own search is one ranked list and each issue
  the search plan found is one more, its queries fused first. An issue with two queries
  no longer outvotes an issue with one, and three rewrites no longer outvote the
  question three to one.

Taking the lists in turns (the best of each, then the second best of each) was tried and
dropped: it did worse than fusion at every size (docs/adr/0014-issue-by-issue-search.md).

One passage per provision, as before; a provision the question names comes first.
"""

from __future__ import annotations

from collections.abc import Sequence

from oluso.core.models import Chunk
from oluso.core.retrieval.fusion import reciprocal_rank_fusion
from oluso.core.retrieval.links import ProvisionLinks
from oluso.core.retrieval.models import unit_label


def fuse_lists(lists: Sequence[Sequence[Chunk]]) -> list[Chunk]:
    """One ranking from several, by reciprocal rank fusion."""
    by_id = {c.chunk_id: c for lst in lists for c in lst}
    fused = reciprocal_rank_fusion([[c.chunk_id for c in lst] for lst in lists])
    return [by_id[chunk_id] for chunk_id, _ in fused]


def select_passages(
    lists: Sequence[Sequence[Chunk]],
    budget: int,
    named: Sequence[str] = (),
    links: ProvisionLinks | None = None,
    link_places: int = 0,
) -> list[Chunk]:
    """Up to ``budget`` passages, one per provision, from the fused ``lists``.

    ``lists[0]`` is the search with the question itself; the rest are one per issue.
    With ``links``, up to ``link_places`` of the places go to provisions linked to
    those already chosen (``core/retrieval/links.py``), best-ranked provision first.
    """
    ranking = fuse_lists(lists)
    first = [c for c in ranking if unit_label(c) in set(named)]
    places = min(link_places, budget // 2) if links is not None else 0
    chosen: list[Chunk] = []
    units: set[str] = set()

    def take(chunk: Chunk, limit: int) -> None:
        if len(chosen) < limit and unit_label(chunk) not in units:
            units.add(unit_label(chunk))
            chosen.append(chunk)

    for chunk in first + ranking:
        take(chunk, budget - places)
    if links is not None:
        best = {}
        for chunk in ranking:
            best.setdefault(unit_label(chunk), chunk)
        for found in list(chosen):
            for label in links.linked(unit_label(found)):
                passage = best.get(label) or links.passage(label)
                if passage is not None:
                    take(passage, budget)
    for chunk in ranking:
        take(chunk, budget)
    return chosen
