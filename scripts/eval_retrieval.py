"""Run the retrieval evaluation (``make eval``).

Writes ``evals/results/latest.json`` and the generated section of
``docs/evaluation.md``. Needs the model cached (``make download-model``) and a
current index (``make build-index``); refuses a golden set whose hash changed.
"""

from __future__ import annotations

import json
from datetime import date
from importlib.metadata import version

import yaml

from oluso.adapters.corpus_files import load_chunks, load_manifest
from oluso.adapters.fastembed_embedder import FastEmbedEmbedder
from oluso.adapters.hybrid_retriever import HybridRetriever
from oluso.adapters.vector_index import load_index, rows_per_chunk
from oluso.config import load_retrieval, load_sources, project_root
from oluso.core.retrieval.golden import GoldenSet
from oluso.evaluation.retrieval import (
    Configuration,
    evaluate,
    render_markdown,
    replace_generated,
    verified_hash,
)

ROOT = project_root()
GOLDEN = ROOT / "evals" / "retrieval" / "golden.yaml"
GOLDEN_HASH = ROOT / "evals" / "retrieval" / "golden.sha256"
RESULTS = ROOT / "evals" / "results" / "latest.json"
DOC = ROOT / "docs" / "evaluation.md"


def main() -> None:
    golden_sha = verified_hash(GOLDEN, GOLDEN_HASH)
    golden = GoldenSet.model_validate(yaml.safe_load(GOLDEN.read_text(encoding="utf-8")))

    config = load_retrieval()
    processed = load_sources().processed_path()
    chunks = load_chunks(processed)
    embeddings, index_manifest = load_index(config.index_path(), processed, config.embedding_model)

    def retriever(
        query_prefix: str = config.query_prefix, cap: int | None = None, weight: float = 1.0
    ) -> HybridRetriever:
        embedder = FastEmbedEmbedder(
            config.embedding_model, config.model_cache_path(), query_prefix
        )
        return HybridRetriever(
            chunks,
            embeddings,
            embedder,
            rrf_k=config.rrf_k,
            candidates=config.candidates,
            max_per_provision=cap,
            template_units=config.template_units,
            template_weight=weight,
            rows_per_chunk=rows_per_chunk(chunks, index_manifest),
        )

    # Each step adds one thing to the one before, so the table shows what each is worth.
    main_retriever = retriever()
    capped = retriever(cap=config.max_per_provision)
    tuned = retriever(cap=config.max_per_provision, weight=config.template_weight)
    boost = config.reference_boost
    configurations = [
        Configuration("bm25", "BM25 only", main_retriever, "bm25", False),
        Configuration("dense", "Dense only", main_retriever, "dense", False),
        Configuration(
            "dense_no_prefix", "Dense only, no BGE query prefix", retriever(""), "dense", False
        ),
        Configuration("hybrid", "Hybrid (RRF)", main_retriever, "hybrid", False),
        Configuration("hybrid_boost", "Hybrid + reference boost", main_retriever, "hybrid", True),
        Configuration("capped", "… + one chunk per provision", capped, "hybrid", boost),
        Configuration("tuned", "… + templates down-weighted", tuned, "hybrid", boost),
        Configuration("topics", "… + topic map", tuned, "hybrid", boost, topics=True),
    ]
    # Exactly what config/retrieval.yaml, and so the app, uses.
    headline = "topics" if config.topic_map else "tuned"
    results = evaluate(golden, configurations, headline, progress=lambda s: print(f"  {s}"))

    groups = golden.groups()
    report = {
        "meta": {
            "eval": "retrieval",
            "answer_key_status": golden.answer_key_status,
            "date": date.today().isoformat(),
            "golden_version": golden.version,
            "golden_sha256": golden_sha,
            "counts": {
                "test": len(groups["test"]),
                "dev": len(groups["dev"]),
                "user_written": len(groups["user_written"]),
                "out_of_scope": len(golden.out_of_scope),
            },
            "corpus_version": golden.corpus_version,
            "parser_version": load_manifest(processed)["parser_version"],
            "chunks_sha256": index_manifest["chunks_sha256"],
            "embedding_model": config.embedding_model,
            "fastembed_version": version("fastembed"),
            "query_prefix": config.query_prefix,
            "rrf_k": config.rrf_k,
            "candidates": config.candidates,
            "split_chunks": index_manifest["split_chunks"],
            "max_per_provision": config.max_per_provision,
            "template_units": list(config.template_units),
            "template_weight": config.template_weight,
            "topic_map": config.topic_map,
        },
        "results": results,
    }
    RESULTS.parent.mkdir(parents=True, exist_ok=True)
    RESULTS.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    DOC.write_text(
        replace_generated(DOC.read_text(encoding="utf-8"), render_markdown(report)) + "",
        encoding="utf-8",
    )
    test = results["configurations"][headline]["groups"]["test"]
    print(
        f"{golden.answer_key_status.upper()}: test hit@5 {test['hit_at_5']:.0%}, "
        f"recall@5 {test['recall_at_5']:.0%}, MRR@10 {test['mrr_at_10']:.2f}. "
        f"Wrote {RESULTS.relative_to(ROOT)} and {DOC.relative_to(ROOT)}"
    )


if __name__ == "__main__":
    main()
