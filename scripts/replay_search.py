"""Replay last night's search queries to compare ways of choosing passages, offline.

The first full live run lost key provisions between search and answer: the right
provision was found, then pushed out of a six-passage shortlist (docs/evaluation.md).
This replays the queries the model wrote that night (``evals/ask/replay_queries_*.yaml``)
against the current index, with no model call, and counts how many answer-key
provisions reach the passages the model would be shown.

Compared:

- **before**: the question and its queries fused into one ranking, 6 passages;
- **now**: ``select_passages`` (one vote per issue), 10 passages, and 12 for comparison;
- **turns**: the best of each list, then the second best of each, and so on. Tried
  and dropped: it did worse than fusion at the same number of passages.

The saved queries came from search prompt version 2, which did not group them by
issue, so each query stands for an issue: "now" and "fused" then pick the same
passages, and the gain shown is the number of passages, not the new search prompt.

Run with ``python scripts/replay_search.py``. Results carry the golden set's label.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence

import yaml

from oluso.adapters.corpus_files import load_chunks
from oluso.config import load_sources, project_root
from oluso.core.models import Chunk
from oluso.core.retrieval.golden import GoldenSet
from oluso.core.retrieval.links import ProvisionLinks
from oluso.core.retrieval.models import unit_label
from oluso.core.retrieval.query_refs import refs_in_query
from oluso.core.retrieval.selection import fuse_lists, select_passages
from oluso.services.retrieval import get_retriever

ROOT = project_root()
REPLAY = ROOT / "evals" / "ask" / "replay_queries_2026-12-30.yaml"
GOLDEN = ROOT / "evals" / "retrieval" / "golden.yaml"
# The questions whose answers missed the law in the live run (docs/evaluation.md).
FOCUS = ["U02", "U03", "U12", "U13", "U14", "U16"]
DEPTH = 20
# The "major importance" link was written after reading these two answers (ADR 0015).
WRITTEN_AFTER = {"U02", "U03"}


def _one_per_provision(ranking: Sequence[Chunk], named: list[str], budget: int):
    first = [c for c in ranking if unit_label(c) in set(named)]
    chosen, seen = [], set()
    for chunk in first + list(ranking):
        if unit_label(chunk) not in seen:
            seen.add(unit_label(chunk))
            chosen.append(chunk)
    return chosen[:budget]


def fused(budget: int) -> Callable:
    """Ask the Law until 31 December 2026 (with 6): the question and every query fused."""

    def choose(question_list, query_lists, named):
        return _one_per_provision(fuse_lists([question_list, *query_lists]), named, budget)

    return choose


def issues(budget: int) -> Callable:
    """Ask the Law now (with 10): ``select_passages``, one vote per issue.

    The saved queries are a flat list, so each one stands for an issue here; with the
    new plan an issue's queries are fused first, so it still gets one vote.
    """

    def choose(question_list, query_lists, named):
        return select_passages([question_list, *query_lists], budget, named)

    return choose


def linked(budget: int, places: int = 3) -> Callable:
    """With provision links (ADR 0015): up to ``places`` places for linked provisions."""
    links = ProvisionLinks(load_chunks(load_sources().processed_path()))

    def choose(question_list, query_lists, named):
        return select_passages([question_list, *query_lists], budget, named, links, places)

    return choose


def turns(budget: int) -> Callable:
    """Tried and dropped: the best of each list, then the second best of each, ..."""

    def choose(question_list, query_lists, named):
        lists = [_one_per_provision(x, [], len(x)) for x in (question_list, *query_lists)]
        order = [lst[i] for i in range(max(map(len, lists))) for lst in lists if i < len(lst)]
        return _one_per_provision(order + fuse_lists(lists), named, budget)

    return choose


METHODS: dict[str, Callable] = {
    "before (6)": fused(6),
    "fused, 10": fused(10),
    "now (10)": issues(10),
    "now, 12": issues(12),
    "turns, 10": turns(10),
    "links, 10": linked(10),
    "links, 6": linked(6),
}


def main() -> None:
    golden = GoldenSet.model_validate(yaml.safe_load(GOLDEN.read_text(encoding="utf-8")))
    replay: dict[str, Sequence[str]] = yaml.safe_load(REPLAY.read_text(encoding="utf-8"))
    questions = {q.id: q for q in golden.questions + golden.user_written}
    retriever = get_retriever()
    found = {m: 0 for m in METHODS}
    fair = {m: 0 for m in METHODS}
    fair_total = 0
    complete = {m: 0 for m in METHODS}
    total = 0
    rows = []
    for qid in sorted(replay):
        q = questions[qid]
        question_list = retriever.retrieve(q.question, k=DEPTH)
        query_lists = [retriever.retrieve(query, k=DEPTH) for query in replay[qid]]
        named = [str(r) for r in refs_in_query(q.question)]
        relevant = set(q.relevant)
        total += len(relevant)
        fair_total += 0 if qid in WRITTEN_AFTER else len(relevant)
        shown = {}
        for name, method in METHODS.items():
            units = {unit_label(c) for c in method(question_list, query_lists, named)}
            hit = relevant & units
            found[name] += len(hit)
            fair[name] += 0 if qid in WRITTEN_AFTER else len(hit)
            complete[name] += hit == relevant
            shown[name] = hit
        if qid in FOCUS:
            rows.append((qid, sorted(relevant), {m: sorted(h) for m, h in shown.items()}))

    print(f"Answer key: {golden.answer_key_status}")
    print(f"{len(replay)} questions, {total} answer-key provisions\n")
    print(f"{'method':<14}{'provisions shown':>20}{'questions with all shown':>28}")
    for name in METHODS:
        print(
            f"{name:<14}{found[name]:>10}/{total} ({found[name] / total:.0%})"
            f"{complete[name]:>18}/{len(replay)}"
        )
    print(f"\nWithout U02 and U03 ({fair_total} provisions):")
    for name in METHODS:
        print(f"  {name:<14}{fair[name]:>4}/{fair_total} ({fair[name] / fair_total:.0%})")
    print("\nThe questions whose answers missed the law:")
    for qid, relevant, shown in rows:
        print(f"  {qid}  key: {', '.join(relevant)}")
        for name, hit in shown.items():
            missing = sorted(set(relevant) - set(hit))
            print(f"      {name:<12} missing: {', '.join(missing) or 'none'}")


if __name__ == "__main__":
    main()
