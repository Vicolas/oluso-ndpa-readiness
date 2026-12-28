"""The committed embedding index: ``corpus/index/embeddings.npy`` plus a manifest.

At 206 chunks x 384 dimensions the whole index is about 320 KB, so a NumPy
file and a matrix product replace a vector database (docs/adr/0006). Rows follow
the order of ``corpus/processed/chunks.jsonl``: one row per chunk, except that a
chunk too long for the model has one row per part (``split_chunks`` in the
manifest gives the number; see ``core/retrieval/split.py``).

**Staleness.** The manifest records the SHA-256 of ``chunks.jsonl`` and the
model id. Loading refuses an index built from other chunks or another model,
so a re-chunked corpus cannot be searched with old vectors by mistake.
"""

from __future__ import annotations

import hashlib
import json
from importlib.metadata import version
from pathlib import Path

import numpy as np

from oluso.adapters.corpus_files import CHUNKS_FILE
from oluso.core.models import Chunk

EMBEDDINGS_FILE = "embeddings.npy"
INDEX_MANIFEST_FILE = "manifest.json"


class StaleIndexError(RuntimeError):
    """The index does not match the current chunks or embedding model."""


def chunks_sha256(processed_dir: Path) -> str:
    return hashlib.sha256((processed_dir / CHUNKS_FILE).read_bytes()).hexdigest()


def write_index(
    index_dir: Path,
    chunks: list[Chunk],
    embeddings: np.ndarray,
    *,
    model_id: str,
    processed_dir: Path,
    split: dict[str, int] | None = None,
) -> dict:
    split = split or {}
    if embeddings.shape[0] != sum(split.get(c.chunk_id, 1) for c in chunks):
        raise ValueError("one embedding per chunk, or per part of a split chunk, is required")
    index_dir.mkdir(parents=True, exist_ok=True)
    np.save(index_dir / EMBEDDINGS_FILE, embeddings.astype(np.float32), allow_pickle=False)
    manifest = {
        "model_id": model_id,
        "dimensions": int(embeddings.shape[1]),
        "fastembed_version": version("fastembed"),
        "chunks": len(chunks),
        "chunks_sha256": chunks_sha256(processed_dir),
        "corpus_version": chunks[0].corpus_version if chunks else None,
        "normalised": True,
        "rows": int(embeddings.shape[0]),
        # Chunks longer than the model's 512-token input, and how many parts each
        # was embedded in. The citable chunk itself is not split.
        "split_chunks": split,
    }
    (index_dir / INDEX_MANIFEST_FILE).write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n"
    )
    return manifest


def load_index(index_dir: Path, processed_dir: Path, model_id: str) -> tuple[np.ndarray, dict]:
    manifest_path = index_dir / INDEX_MANIFEST_FILE
    if not manifest_path.exists():
        raise StaleIndexError(f"No index in {index_dir}. Run `make build-index`.")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest["model_id"] != model_id:
        raise StaleIndexError(
            f"Index built with {manifest['model_id']}, but {model_id} is configured. "
            "Run `make build-index`."
        )
    if manifest["chunks_sha256"] != chunks_sha256(processed_dir):
        raise StaleIndexError(
            "chunks.jsonl changed since the index was built. Run `make build-index`."
        )
    embeddings = np.load(index_dir / EMBEDDINGS_FILE, allow_pickle=False)
    if embeddings.shape != (manifest["rows"], manifest["dimensions"]):
        raise StaleIndexError(f"embeddings.npy has shape {embeddings.shape}, manifest disagrees.")
    return embeddings, manifest


def rows_per_chunk(chunks: list[Chunk], manifest: dict) -> list[int]:
    """How many consecutive embedding rows belong to each chunk."""
    return [manifest["split_chunks"].get(c.chunk_id, 1) for c in chunks]
