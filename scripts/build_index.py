"""Embed every corpus chunk and write corpus/index/ (``make build-index``).

Needs the embedding model in the local cache (``make download-model``). Run it
after every ``make build-corpus``: the retriever refuses an index whose chunks
or model do not match (``StaleIndexError``).
"""

from __future__ import annotations

from oluso.adapters.corpus_files import load_chunks
from oluso.adapters.fastembed_embedder import FastEmbedEmbedder
from oluso.adapters.vector_index import write_index
from oluso.config import load_retrieval, load_sources
from oluso.core.retrieval.split import split_for_embedding


def main() -> None:
    config = load_retrieval()
    processed = load_sources().processed_path()
    chunks = load_chunks(processed)
    embedder = FastEmbedEmbedder(config.embedding_model, config.model_cache_path())
    parts = [
        split_for_embedding(c.text, lambda t: embedder.count_truncated([t]) == 0) for c in chunks
    ]
    embeddings = embedder.embed_documents([text for texts in parts for text in texts])
    split = {c.chunk_id: len(p) for c, p in zip(chunks, parts, strict=True) if len(p) > 1}
    manifest = write_index(
        config.index_path(),
        chunks,
        embeddings,
        model_id=embedder.model_id,
        processed_dir=processed,
        split=split,
    )
    print(
        f"Embedded {manifest['chunks']} chunks with {manifest['model_id']} "
        f"({manifest['dimensions']} dimensions); {len(split)} longer than 512 tokens, "
        f"embedded in parts: {split}. Wrote {config.index_path()}"
    )


if __name__ == "__main__":
    main()
