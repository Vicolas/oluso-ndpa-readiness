"""The ``Embedder`` port on fastembed: a small ONNX model run locally on the CPU.

Questions are embedded on this machine, so nothing a user types is sent to an
embedding API. The model files come from Hugging Face once (``make
download-model``) and are then read from ``model_cache_dir``.

**Offline by default.** ``allow_download=False`` loads from the cache only and
fails with a clear message if the model is missing, instead of quietly
reaching the network. Pilot Mode must use it that way (docs/adr/0006).
"""

from __future__ import annotations

import os
from collections.abc import Sequence
from pathlib import Path

import numpy as np
from fastembed import TextEmbedding

# huggingface_hub otherwise sends usage telemetry when it downloads.
os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")


class ModelNotDownloadedError(RuntimeError):
    """The embedding model is not in the local cache and downloading is not allowed."""


class FastEmbedEmbedder:
    def __init__(
        self,
        model_id: str,
        cache_dir: Path,
        query_prefix: str = "",
        allow_download: bool = False,
    ) -> None:
        self.model_id = model_id
        self.query_prefix = query_prefix
        try:
            self._model = TextEmbedding(
                model_name=model_id,
                cache_dir=str(cache_dir),
                local_files_only=not allow_download,
            )
        except Exception as error:  # fastembed raises several types for a missing model
            if allow_download:
                raise
            raise ModelNotDownloadedError(
                f"{model_id} is not in {cache_dir}. Run `make download-model` once "
                "(needs internet); after that no network is needed."
            ) from error
        self.dim = int(self._model.embedding_size)

    def embed_documents(self, texts: Sequence[str]) -> np.ndarray:
        """Embed corpus chunks: no prefix (BGE's instruction is for queries only)."""
        return self._normalised(list(self._model.passage_embed(list(texts))))

    def embed_query(self, text: str) -> np.ndarray:
        # fastembed 0.9.1 does not add BGE's query instruction itself; checked in its source.
        return self._normalised(list(self._model.query_embed(self.query_prefix + text)))[0]

    def count_truncated(self, texts: Sequence[str]) -> int:
        """How many texts exceed the model's input limit (512 tokens) and are cut short."""
        tokenizer = self._model.model.tokenizer  # type: ignore[attr-defined]
        return sum(1 for enc in tokenizer.encode_batch(list(texts)) if enc.overflowing)

    @staticmethod
    def _normalised(vectors: list[np.ndarray]) -> np.ndarray:
        matrix = np.asarray(vectors, dtype=np.float32)
        norms = np.linalg.norm(matrix, axis=1, keepdims=True)
        return matrix / np.where(norms == 0, 1, norms)
