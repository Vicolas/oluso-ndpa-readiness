"""Score retrieval against the golden set and render the results.

Each configuration (BM25 alone, dense alone, hybrid, then each addition to it)
answers every question with its top 10 chunks; the metrics in
``core/retrieval/metrics.py`` score them per group:

* ``test``: held-out questions written from the corpus: the headline numbers;
* ``dev``: questions that may be looked at while tuning;
* ``user_written``: the project owner's own questions, reported separately.

Out-of-scope probes are not scored; their top similarity and BM25 scores are
recorded next to the in-scope ones to inform the "not found" threshold (M3).

Every output carries ``answer_key_status``: until the owner has reviewed the
golden set, results are "provisional: answer key not yet human-reviewed".
"""

from __future__ import annotations

import hashlib
import statistics
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from oluso.adapters.hybrid_retriever import HybridRetriever, Mode
from oluso.core.retrieval.golden import GoldenQuestion, GoldenSet
from oluso.core.retrieval.metrics import QuestionScore, score_question, summarise
from oluso.core.retrieval.models import unit_label

K = 5
MRR_K = 10


class GoldenSetChangedError(RuntimeError):
    """golden.yaml does not match its recorded hash."""


def verified_hash(golden_path: Path, hash_path: Path) -> str:
    actual = hashlib.sha256(golden_path.read_bytes()).hexdigest()
    recorded = hash_path.read_text(encoding="utf-8").split()[0]
    if actual != recorded:
        raise GoldenSetChangedError(
            f"{golden_path.name} does not match {hash_path.name}: a changed answer key needs "
            "a new version and a new recorded hash before it can be scored."
        )
    return actual


@dataclass(frozen=True)
class Configuration:
    key: str
    label: str
    retriever: HybridRetriever
    mode: Mode
    boost: bool
    topics: bool = False


def _rank(config: Configuration, question: str) -> list[str]:
    results = config.retriever.search(
        question, k=MRR_K, mode=config.mode, boost=config.boost, topics=config.topics
    )
    return [unit_label(r.chunk) for r in results]


def _score(config: Configuration, questions: tuple[GoldenQuestion, ...]) -> list[QuestionScore]:
    return [
        score_question(q.id, _rank(config, q.question), set(q.relevant), K, MRR_K)
        for q in questions
    ]


def _spread(values: list[float]) -> dict[str, float]:
    return {
        "min": round(min(values), 4),
        "median": round(statistics.median(values), 4),
        "max": round(max(values), 4),
    }


def evaluate(
    golden: GoldenSet,
    configurations: list[Configuration],
    headline: str,
    progress: Callable[[str], None] = lambda _: None,
) -> dict:
    by_id = {q.id: q for q in (*golden.questions, *golden.user_written)}
    results: dict = {"configurations": {}, "headline": headline}
    for config in configurations:
        progress(config.label)
        groups = {}
        per_question = {}
        for name, questions in golden.groups().items():
            scores = _score(config, questions)
            groups[name] = summarise(scores).model_dump()
            per_question.update({s.id: s.model_dump() for s in scores})
        results["configurations"][config.key] = {
            "label": config.label,
            "groups": groups,
            "questions": per_question,
        }

    headline_questions = results["configurations"][headline]["questions"]
    styles: dict[str, list[float]] = {}
    for q in golden.questions:
        styles.setdefault(q.style, []).append(headline_questions[q.id]["hit"])
    results["hit_at_5_by_style"] = {
        style: {"n": len(hits), "hit_at_5": sum(hits) / len(hits)}
        for style, hits in sorted(styles.items())
    }
    results["misses"] = [
        {
            "id": qid,
            "question": by_id[qid].question,
            "relevant": list(by_id[qid].relevant),
            "retrieved": score["retrieved"],
            "recall": score["recall"],
        }
        for qid, score in headline_questions.items()
        if score["recall"] < 1.0
    ]

    retriever = next(c.retriever for c in configurations if c.key == headline)
    in_scope = [retriever.best_scores(q.question) for q in by_id.values()]
    out_scope = [retriever.best_scores(p.question) for p in golden.out_of_scope]
    results["score_separation"] = {
        "in_scope": {
            "n": len(in_scope),
            "top_dense_similarity": _spread([d for d, _ in in_scope]),
            "top_bm25": _spread([b for _, b in in_scope]),
        },
        "out_of_scope": {
            "n": len(out_scope),
            "top_dense_similarity": _spread([d for d, _ in out_scope]),
            "top_bm25": _spread([b for _, b in out_scope]),
        },
        "out_of_scope_questions": [
            {"id": p.id, "top_dense_similarity": round(d, 4), "top_bm25": round(b, 4)}
            for p, (d, b) in zip(golden.out_of_scope, out_scope, strict=True)
        ],
    }
    return results


# --------------------------------------------------------------------------- #
# Markdown
# --------------------------------------------------------------------------- #

BEGIN = "<!-- BEGIN GENERATED: retrieval (make eval) -->"
END = "<!-- END GENERATED: retrieval -->"
GROUP_TITLES = {
    "test": "Test (held out)",
    "dev": "Dev",
    "user_written": "Owner's questions",
    "user_written_after_live_run": "Owner's questions written after the live run (U21 to U30)",
}


def _pct(value: float) -> str:
    return f"{value * 100:.0f}%"


def render_markdown(report: dict) -> str:
    meta = report["meta"]
    results = report["results"]
    configs = results["configurations"]
    lines = [
        BEGIN,
        "",
        f"> **{meta['answer_key_status'].capitalize()}.** The answer key (golden set version "
        f"`{meta['golden_version']}`) is a draft, not yet human-reviewed: "
        "the project owner has still to confirm it. Treat every number below as provisional.",
        "",
        f"- Run: {meta['date']} · corpus `{meta['corpus_version']}` (parser "
        f"{meta['parser_version']}) · model `{meta['embedding_model']}` (fastembed "
        f"{meta['fastembed_version']})",
        f"- Golden set `{meta['golden_version']}`, SHA-256 `{meta['golden_sha256'][:12]}…`: "
        f"{meta['counts']['test']} test, {meta['counts']['dev']} dev, "
        f"{meta['counts']['user_written']} owner-written questions, "
        f"{meta['counts']['out_of_scope']} out-of-scope probes",
        f"- Metrics at provision level: hit@{K}, recall@{K}, MRR@{MRR_K}. "
        f"Headline configuration: **{configs[results['headline']]['label']}**.",
        "",
    ]
    for group, title in GROUP_TITLES.items():
        n = next(iter(configs.values()))["groups"][group]["n"]
        lines += [
            f"#### {title} (n = {n})",
            "",
            f"| Configuration | hit@{K} | recall@{K} | MRR@{MRR_K} |",
            "|---|---|---|---|",
        ]
        for key, config in configs.items():
            g = config["groups"][group]
            label = f"**{config['label']}**" if key == results["headline"] else config["label"]
            lines.append(
                f"| {label} | {_pct(g['hit_at_5'])} | {_pct(g['recall_at_5'])} | "
                f"{g['mrr_at_10']:.2f} |"
            )
        lines.append("")

    lines += [
        "#### Headline configuration by question style (test and dev)",
        "",
        f"| Style | n | hit@{K} |",
        "|---|---|---|",
    ]
    for style, s in results["hit_at_5_by_style"].items():
        lines.append(f"| {style} | {s['n']} | {_pct(s['hit_at_5'])} |")

    lines += [
        "",
        "#### Questions where the headline configuration missed a labelled provision",
        "",
        f"Recall@{K} below 100%. *Retrieved* lists the provisions of the top {K} chunks.",
        "",
        "| Id | Question | Labelled | Retrieved (top 5) | recall@5 |",
        "|---|---|---|---|---|",
    ]
    for miss in results["misses"]:
        lines.append(
            f"| {miss['id']} | {miss['question']} | {', '.join(miss['relevant'])} | "
            f"{', '.join(miss['retrieved'])} | {_pct(miss['recall'])} |"
        )

    sep = results["score_separation"]
    lines += [
        "",
        "#### Score separation: in-scope vs out-of-scope (for the M3 threshold)",
        "",
        "Best score any chunk receives (min / median / max). No threshold is chosen here.",
        "",
        "| Questions | n | Top dense similarity | Top BM25 score |",
        "|---|---|---|---|",
    ]
    for name in ("in_scope", "out_of_scope"):
        s = sep[name]
        d, b = s["top_dense_similarity"], s["top_bm25"]
        lines.append(
            f"| {name.replace('_', '-')} | {s['n']} | {d['min']:.3f} / {d['median']:.3f} / "
            f"{d['max']:.3f} | {b['min']:.1f} / {b['median']:.1f} / {b['max']:.1f} |"
        )
    lines += ["", END]
    return "\n".join(lines)


def replace_generated(document: str, block: str) -> str:
    start, end = document.index(BEGIN), document.index(END) + len(END)
    return document[:start] + block + document[end:]
