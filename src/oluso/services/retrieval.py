"""Build the corpus retriever once per process (the use case later pages call).

Pilot Mode never downloads: the model must already be cached by
``make download-model``, so a pilot runs with no network for embeddings.
The public demo may download it on first start (Streamlit Community Cloud
has no pre-filled cache).
"""

from __future__ import annotations

from functools import lru_cache

from oluso.adapters.corpus_files import load_chunks
from oluso.adapters.fastembed_embedder import FastEmbedEmbedder
from oluso.adapters.hybrid_retriever import HybridRetriever
from oluso.adapters.vector_index import load_index, rows_per_chunk
from oluso.config import Mode, get_settings, load_retrieval, load_sources


@lru_cache
def get_retriever() -> HybridRetriever:
    config = load_retrieval()
    processed = load_sources().processed_path()
    chunks = load_chunks(processed)
    embeddings, manifest = load_index(config.index_path(), processed, config.embedding_model)
    embedder = FastEmbedEmbedder(
        config.embedding_model,
        config.model_cache_path(),
        config.query_prefix,
        allow_download=get_settings().oluso_mode != Mode.PILOT,
    )
    return HybridRetriever(
        chunks,
        embeddings,
        embedder,
        rrf_k=config.rrf_k,
        candidates=config.candidates,
        reference_boost=config.reference_boost,
        max_per_provision=config.max_per_provision,
        template_units=config.template_units,
        template_weight=config.template_weight,
        topic_map=config.topic_map,
        rows_per_chunk=rows_per_chunk(chunks, manifest),
    )
