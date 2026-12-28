"""Download the embedding model into the local cache (``make download-model``).

Run once with internet access. Afterwards the app, ``make build-index`` and
``make eval`` load the model from the cache, so Pilot Mode works offline.
"""

from __future__ import annotations

from oluso.adapters.fastembed_embedder import FastEmbedEmbedder
from oluso.config import load_retrieval


def main() -> None:
    config = load_retrieval()
    cache = config.model_cache_path()
    embedder = FastEmbedEmbedder(config.embedding_model, cache, allow_download=True)
    # Prove it loads from the cache alone, as Pilot Mode will.
    FastEmbedEmbedder(config.embedding_model, cache, allow_download=False)
    # Hugging Face's cache links snapshot files to blobs: count real files only.
    files = [f for f in cache.rglob("*") if f.is_file() and not f.is_symlink()]
    size_mb = sum(f.stat().st_size for f in files) / 1e6
    print(f"{embedder.model_id} ({embedder.dim} dimensions) cached in {cache} ({size_mb:.0f} MB)")


if __name__ == "__main__":
    main()
