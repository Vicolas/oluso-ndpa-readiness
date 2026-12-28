"""A deterministic stand-in for the embedding model, for tests.

It hashes each token into one of ``dim`` buckets (the "hashing trick") and
normalises the result. Texts that share words get similar vectors, which is
enough to test the dense-search plumbing without downloading a 67 MB model.
It understands no meaning: never use it to judge retrieval quality.
"""

from __future__ import annotations

import hashlib
import math
from collections.abc import Sequence

from oluso.core.retrieval.text import tokenize


class FakeEmbedder:
    def __init__(self, dim: int = 64) -> None:
        self.model_id = f"fake-hashing-{dim}"
        self.dim = dim

    def _vector(self, text: str) -> list[float]:
        vector = [0.0] * self.dim
        for token in tokenize(text):
            # hashlib, not hash(): Python salts str hashes per process.
            digest = hashlib.blake2b(token.encode("utf-8"), digest_size=8).digest()
            vector[int.from_bytes(digest, "big") % self.dim] += 1.0
        norm = math.sqrt(sum(v * v for v in vector))
        return [v / norm for v in vector] if norm else vector

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        return [self._vector(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._vector(text)
