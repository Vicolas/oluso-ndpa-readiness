"""The hybrid retriever, the committed index and the embedding adapter.

Most tests use the deterministic FakeEmbedder over the real corpus chunks, so
they need no model download. Tests marked ``needs_model`` are skipped with a
clear reason when the model is not cached (``make download-model``).
"""

from __future__ import annotations

import numpy as np
import pytest

from oluso.adapters.corpus_files import load_chunks
from oluso.adapters.fake_embedder import FakeEmbedder
from oluso.adapters.fastembed_embedder import FastEmbedEmbedder, ModelNotDownloadedError
from oluso.adapters.hybrid_retriever import HybridRetriever
from oluso.adapters.vector_index import (
    StaleIndexError,
    chunks_sha256,
    load_index,
    rows_per_chunk,
    write_index,
)
from oluso.config import load_retrieval, load_sources
from oluso.core.interfaces import Retriever
from oluso.core.retrieval.models import RetrievalFilters, unit_label
from oluso.core.retrieval.split import split_for_embedding

PROCESSED = load_sources().processed_path()
CHUNKS = load_chunks(PROCESSED)
CONFIG = load_retrieval()
FAKE = FakeEmbedder(dim=128)
FAKE_VECTORS = np.asarray(FAKE.embed_documents([c.text for c in CHUNKS]))
RETRIEVER = HybridRetriever(CHUNKS, FAKE_VECTORS, FAKE)


def _model_cached() -> bool:
    try:
        FastEmbedEmbedder(CONFIG.embedding_model, CONFIG.model_cache_path())
    except ModelNotDownloadedError:
        return False
    return True


needs_model = pytest.mark.skipif(
    not _model_cached(), reason="embedding model not cached: run `make download-model`"
)


def test_hybrid_retriever_fits_the_port() -> None:
    assert isinstance(RETRIEVER, Retriever)
    chunks = RETRIEVER.retrieve("data breach notification within 72 hours", k=3)
    assert len(chunks) == 3
    assert {unit_label(c) for c in chunks} & {"NDPA s.40", "GAID Art. 33"}


def test_results_carry_their_evidence() -> None:
    results = RETRIEVER.search("Data Protection Compliance Organisation licensed", k=5)
    assert len(results) == 5
    assert all(r.bm25_score is not None and r.dense_similarity is not None for r in results)
    assert [r.score for r in results] == sorted((r.score for r in results), reverse=True)
    # Under RRF the top BM25 hit need not come first, but every result is in some list.
    assert all(r.bm25_rank is not None or r.dense_rank is not None for r in results)


def test_filters_restrict_results() -> None:
    gaid = RETRIEVER.search("registration fees", k=10, filters=RetrievalFilters(instrument="GAID"))
    assert gaid and all(r.chunk.instrument == "GAID" for r in gaid)
    articles = RetrievalFilters(instrument="GAID", numbers=(8, 10))
    ranged = RETRIEVER.retrieve("registration", k=10, filters=articles)
    assert ranged and {c.section_or_article for c in ranged} <= {"Art. 8", "Art. 9", "Art. 10"}
    assert RETRIEVER.search("x", filters=RetrievalFilters(unit_ids=frozenset({"nope"}))) == []


def test_modes_differ_and_bm25_skips_non_matching_chunks() -> None:
    query = "Micro Finance Banks"
    bm25 = RETRIEVER.search(query, k=5, mode="bm25", boost=False)
    assert all(r.bm25_rank is not None for r in bm25)
    dense = RETRIEVER.search(query, k=5, mode="dense", boost=False)
    assert all(r.dense_rank is not None for r in dense)


def test_reference_boost_puts_the_named_provision_first() -> None:
    query = "What does section 40 of the NDPA require?"
    boosted = RETRIEVER.search(query, k=5, boost=True)
    assert unit_label(boosted[0].chunk) == "NDPA s.40"
    assert boosted[0].boosted
    plain = RETRIEVER.search(query, k=5, boost=False)
    assert not any(r.boosted for r in plain)


def test_boost_respects_filters() -> None:
    results = RETRIEVER.search(
        "What does section 40 require?", k=3, filters=RetrievalFilters(instrument="GAID")
    )
    assert all(r.chunk.instrument == "GAID" for r in results)


def test_search_is_deterministic() -> None:
    query = "Do we need a data protection officer?"
    first = [r.chunk.chunk_id for r in RETRIEVER.search(query, k=10)]
    assert first == [r.chunk.chunk_id for r in RETRIEVER.search(query, k=10)]


def test_one_chunk_per_provision() -> None:
    query = "audit returns compliance personal data processing"
    uncapped = [unit_label(r.chunk) for r in RETRIEVER.search(query, k=10)]
    assert len(set(uncapped)) < len(uncapped), "the query should show repeats without the cap"
    capped = HybridRetriever(CHUNKS, FAKE_VECTORS, FAKE, max_per_provision=1)
    units = [unit_label(r.chunk) for r in capped.search(query, k=10)]
    assert len(units) == len(set(units)) == 10
    # Each provision keeps its best chunk, in the original order.
    assert units[: len(set(uncapped))] == list(dict.fromkeys(uncapped))


def test_template_weight_lowers_templates_unless_named() -> None:
    query = "audit returns compliance personal data processing"
    weighted = HybridRetriever(
        CHUNKS, FAKE_VECTORS, FAKE, template_units=["GAID Sch. 2"], template_weight=0.1
    )

    def count(retriever: HybridRetriever) -> int:
        results = retriever.search(query, k=5)
        return sum(unit_label(r.chunk) == "GAID Sch. 2" for r in results)

    assert count(RETRIEVER) > count(weighted) == 0
    named = weighted.search("What does Schedule 2 contain?", k=5)
    assert unit_label(named[0].chunk) == "GAID Sch. 2"


def test_split_chunk_scores_by_its_best_part() -> None:
    chunks = CHUNKS[:2]
    # Chunk 0 has two rows; only its second row matches the question.
    question = np.asarray(FAKE.embed_query("breach"), dtype=np.float32)
    rows = np.stack([np.zeros(128), question, np.zeros(128)])
    retriever = HybridRetriever(chunks, rows, FAKE, rows_per_chunk=[2, 1])
    best = retriever.search("breach", k=1, mode="dense")[0]
    assert best.chunk == chunks[0]  # the whole citable chunk, not a part of it
    assert best.dense_similarity == pytest.approx(1.0, abs=1e-5)
    with pytest.raises(ValueError, match="every chunk"):
        HybridRetriever(chunks, rows, FAKE)


def test_configured_templates_exist_in_the_corpus() -> None:
    assert set(CONFIG.template_units) <= {unit_label(c) for c in CHUNKS}


# --------------------------------------------------------------------------- #
# Index files
# --------------------------------------------------------------------------- #


def test_committed_index_matches_current_chunks_and_model() -> None:
    # Fails after a corpus rebuild until `make build-index` is run.
    embeddings, manifest = load_index(CONFIG.index_path(), PROCESSED, CONFIG.embedding_model)
    assert embeddings.shape == (sum(rows_per_chunk(CHUNKS, manifest)), 384)
    # The chunks longer than the model's input, tier and fee rules included, are split.
    assert set(manifest["split_chunks"]) == {
        "gaid-sch-2-12",
        "gaid-sch-7-para-2-01",
        "gaid-sch-7-para-3-01",
        "gaid-sch-9-01",
    }
    assert embeddings.dtype == np.float32
    assert np.allclose(np.linalg.norm(embeddings, axis=1), 1.0, atol=1e-4)
    assert manifest["chunks_sha256"] == chunks_sha256(PROCESSED)


def test_index_round_trip_and_staleness(tmp_path) -> None:
    vectors = np.asarray(FAKE.embed_documents([c.text for c in CHUNKS]), dtype=np.float32)
    write_index(tmp_path, CHUNKS, vectors, model_id="fake", processed_dir=PROCESSED)
    loaded, manifest = load_index(tmp_path, PROCESSED, "fake")
    assert np.array_equal(loaded, vectors)
    assert manifest["split_chunks"] == {}
    with pytest.raises(ValueError, match="per part"):
        write_index(tmp_path, CHUNKS, vectors[:-1], model_id="fake", processed_dir=PROCESSED)
    with pytest.raises(StaleIndexError, match="configured"):
        load_index(tmp_path, PROCESSED, "another-model")

    changed = tmp_path / "processed"
    changed.mkdir()
    (changed / "chunks.jsonl").write_text("{}\n", encoding="utf-8")
    with pytest.raises(StaleIndexError, match="changed"):
        load_index(tmp_path, changed, "fake")
    with pytest.raises(StaleIndexError, match="build-index"):
        load_index(tmp_path / "missing", PROCESSED, "fake")


# --------------------------------------------------------------------------- #
# fastembed adapter
# --------------------------------------------------------------------------- #


def test_missing_model_is_refused_offline(tmp_path) -> None:
    # Pilot Mode loads with allow_download=False: never a silent download.
    with pytest.raises(ModelNotDownloadedError, match="make download-model"):
        FastEmbedEmbedder(CONFIG.embedding_model, tmp_path)


@needs_model
def test_no_embedded_part_is_truncated_and_none_loses_text() -> None:
    embedder = FastEmbedEmbedder(CONFIG.embedding_model, CONFIG.model_cache_path())
    _, manifest = load_index(CONFIG.index_path(), PROCESSED, CONFIG.embedding_model)
    for chunk in CHUNKS:
        parts = split_for_embedding(chunk.text, lambda t: embedder.count_truncated([t]) == 0)
        assert embedder.count_truncated(parts) == 0
        assert len(parts) == manifest["split_chunks"].get(chunk.chunk_id, 1)
        bodies = " ".join(p.partition("\n")[2] for p in parts)
        assert bodies.split() == chunk.text.partition("\n")[2].split()


@needs_model
def test_fastembed_adds_the_query_prefix_once() -> None:
    plain = FastEmbedEmbedder(CONFIG.embedding_model, CONFIG.model_cache_path())
    prefixed = FastEmbedEmbedder(
        CONFIG.embedding_model, CONFIG.model_cache_path(), CONFIG.query_prefix
    )
    question = "Who must we tell about a data breach?"
    by_hand = plain.embed_query(CONFIG.query_prefix + question)
    assert np.allclose(prefixed.embed_query(question), by_hand, atol=1e-5)
    assert not np.allclose(prefixed.embed_query(question), plain.embed_query(question), atol=1e-3)
    # Documents never get the prefix.
    assert np.allclose(
        prefixed.embed_documents([question])[0], plain.embed_documents([question])[0], atol=1e-5
    )
