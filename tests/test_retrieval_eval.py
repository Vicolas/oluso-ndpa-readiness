"""Retrieval quality must not regress below the first recorded run.

Floors come from the first `make eval` run (2026-12-15, golden set draft-1):
held-out test hit@5 75%, MRR@10 0.65 for the headline configuration. Each floor
sits about one question (3.6 points) below that, so a single borderline
question flipping does not fail the build, while a real regression does.

The answer key is provisional (not yet reviewed by the project owner), so
these floors are too; re-set them when the reviewed golden set is frozen.
Skipped when the embedding model is not cached (`make download-model`).
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

from oluso.adapters.fastembed_embedder import FastEmbedEmbedder, ModelNotDownloadedError
from oluso.config import load_retrieval
from oluso.core.retrieval.golden import GoldenSet
from oluso.evaluation.retrieval import Configuration, evaluate
from oluso.services.retrieval import get_retriever

ROOT = Path(__file__).resolve().parents[1]
TEST_HIT_AT_5_FLOOR = 0.71
TEST_MRR_FLOOR = 0.60


def _model_cached() -> bool:
    config = load_retrieval()
    try:
        FastEmbedEmbedder(config.embedding_model, config.model_cache_path())
    except ModelNotDownloadedError:
        return False
    return True


@pytest.mark.skipif(not _model_cached(), reason="embedding model not cached: make download-model")
def test_headline_retrieval_meets_its_floor() -> None:
    golden = GoldenSet.model_validate(
        yaml.safe_load((ROOT / "evals/retrieval/golden.yaml").read_text(encoding="utf-8"))
    )
    retriever = get_retriever()
    headline = Configuration("headline", "headline", retriever, "hybrid", retriever.reference_boost)
    results = evaluate(golden, [headline], "headline")
    test = results["configurations"]["headline"]["groups"]["test"]
    assert test["hit_at_5"] >= TEST_HIT_AT_5_FLOOR, test
    assert test["mrr_at_10"] >= TEST_MRR_FLOOR, test


def test_published_results_match_the_answer_key_status_and_readme() -> None:
    # The README and docs quote latest.json; none may drop the provisional label.
    golden = GoldenSet.model_validate(
        yaml.safe_load((ROOT / "evals/retrieval/golden.yaml").read_text(encoding="utf-8"))
    )
    report = json.loads((ROOT / "evals/results/latest.json").read_text(encoding="utf-8"))
    meta, results = report["meta"], report["results"]
    assert meta["answer_key_status"] == golden.answer_key_status
    assert meta["golden_version"] == golden.version

    test = results["configurations"][results["headline"]]["groups"]["test"]
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    row = f"hit@5 {test['hit_at_5'] * 100:.0f}%, MRR@10 {test['mrr_at_10']:.2f}"
    assert row in readme, f"README results row out of date: expected {row!r}"
    status = golden.answer_key_status
    assert status.capitalize() in readme
    assert status.capitalize() in (ROOT / "docs/evaluation.md").read_text(encoding="utf-8")
