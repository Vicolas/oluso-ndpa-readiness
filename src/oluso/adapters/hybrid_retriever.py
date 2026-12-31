"""The ``Retriever`` port: BM25 keyword search plus dense embeddings, fused with RRF.

Why both: BM25 finds exact legal wording ("Data Protection Compliance
Organisation", "72 hours"); embeddings find meaning when the question uses
none of the law's words ("someone hacked our email list"). Reciprocal Rank
Fusion merges the two rankings without having to reconcile their scores.

Steps for one question:

1. Keep only chunks that pass the filters.
2. BM25 ranks them (chunks sharing no word with the question are left out);
   cosine similarity ranks them by meaning. Each list keeps ``candidates``.
3. If the topic map is on, provisions whose everyday phrases appear in the
   question (``core/knowledge/topic_map.yaml``) form a third list, each
   represented by its chunk most similar to the question. RRF fuses the lists.
   Chunks of the template schedules (blank forms) have their fused score
   multiplied by ``template_weight``.
4. If enabled, the reference boost moves a provision the question names
   ("section 40") to the top, templates included.
5. Only the best ``max_per_provision`` chunks of each provision are kept, so one
   long schedule cannot fill the results. This holds under filters too.

A chunk too long for the embedding model has several rows in ``embeddings``
(``rows_per_chunk``); its similarity is that of its best-matching row.

``mode`` ("bm25", "dense", "hybrid") and ``boost`` exist so the evaluation can
score each part on its own (the ablation in docs/evaluation.md).
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Collection, Sequence
from typing import Literal

import numpy as np
from rank_bm25 import BM25Okapi

from oluso.core.interfaces import Embedder
from oluso.core.models import Chunk
from oluso.core.retrieval.fusion import RRF_K, reciprocal_rank_fusion
from oluso.core.retrieval.models import RetrievalFilters, RetrievedChunk, unit_label
from oluso.core.retrieval.query_refs import named_front, refs_in_query
from oluso.core.retrieval.text import tokenize
from oluso.core.retrieval.topics import topic_ranking

Mode = Literal["bm25", "dense", "hybrid"]


class HybridRetriever:
    def __init__(
        self,
        chunks: list[Chunk],
        embeddings: np.ndarray,
        embedder: Embedder,
        *,
        rrf_k: int = RRF_K,
        candidates: int = 50,
        reference_boost: bool = True,
        max_per_provision: int | None = None,
        template_units: Collection[str] = (),
        template_weight: float = 1.0,
        rows_per_chunk: Sequence[int] | None = None,
        topic_map: bool = False,
    ) -> None:
        rows = np.ones(len(chunks), dtype=int) if rows_per_chunk is None else rows_per_chunk
        rows = np.asarray(rows, dtype=int)
        if len(rows) != len(chunks) or (rows < 1).any() or rows.sum() != embeddings.shape[0]:
            raise ValueError("every chunk needs at least one embedding, and every row a chunk")
        self.chunks = chunks
        self.embeddings = np.asarray(embeddings, dtype=np.float32)
        self.embedder = embedder
        self.rrf_k = rrf_k
        self.candidates = candidates
        self.reference_boost = reference_boost
        self.max_per_provision = max_per_provision
        self.template_units = frozenset(template_units)
        self.template_weight = template_weight
        self.topic_map = topic_map
        self._first_row = np.concatenate([[0], np.cumsum(rows)[:-1]]).astype(int)
        # BM25 is rebuilt in memory on load (milliseconds at this size), so no
        # pickled index is committed.
        self._bm25 = BM25Okapi([tokenize(c.text) for c in chunks])
        self._position = {c.chunk_id: i for i, c in enumerate(chunks)}
        self._unit_of = {c.chunk_id: unit_label(c) for c in chunks}

    # ------------------------------------------------------------------ #
    # Port
    # ------------------------------------------------------------------ #

    def retrieve(
        self, query: str, k: int = 5, filters: RetrievalFilters | None = None
    ) -> list[Chunk]:
        return [r.chunk for r in self.search(query, k=k, filters=filters)]

    # ------------------------------------------------------------------ #
    # Scored search
    # ------------------------------------------------------------------ #

    def search(
        self,
        query: str,
        k: int = 5,
        filters: RetrievalFilters | None = None,
        mode: Mode = "hybrid",
        boost: bool | None = None,
        topics: bool | None = None,
    ) -> list[RetrievedChunk]:
        allowed = np.array([filters is None or filters.matches(c) for c in self.chunks])
        if not allowed.any():
            return []

        bm25_scores, similarity = self._raw_scores(query)
        bm25_ids = self._top(bm25_scores, allowed & (bm25_scores > 0))
        dense_ids = self._top(similarity, allowed)
        rankings = {"bm25": [bm25_ids], "dense": [dense_ids], "hybrid": [bm25_ids, dense_ids]}
        if mode == "hybrid" and (self.topic_map if topics is None else topics):
            rankings["hybrid"].append(self._topic_ids(query, similarity, allowed))
        fused = reciprocal_rank_fusion(rankings[mode], k=self.rrf_k)
        scores = {cid: score * self._weight(cid) for cid, score in fused}
        # sorted() is stable, so equal scores keep the fusion's deterministic order.
        order = sorted(scores, key=lambda cid: -scores[cid])

        boosted: list[str] = []
        if self.reference_boost if boost is None else boost:
            named = [str(r) for r in refs_in_query(query)]
            unit_of = {cid: u for cid, u in self._unit_of.items() if allowed[self._position[cid]]}
            boosted = named_front(order, named, unit_of)
            order = boosted + [cid for cid in order if cid not in boosted]
        order = self._capped(order)

        bm25_rank = {cid: r for r, cid in enumerate(bm25_ids, start=1)}
        dense_rank = {cid: r for r, cid in enumerate(dense_ids, start=1)}
        results = []
        for chunk_id in order[:k]:
            i = self._position[chunk_id]
            results.append(
                RetrievedChunk(
                    chunk=self.chunks[i],
                    score=scores.get(chunk_id, 0.0),
                    bm25_rank=bm25_rank.get(chunk_id),
                    dense_rank=dense_rank.get(chunk_id),
                    boosted=chunk_id in boosted,
                    bm25_score=float(bm25_scores[i]),
                    dense_similarity=float(similarity[i]),
                )
            )
        return results

    def best_scores(self, query: str) -> tuple[float, float]:
        """The best cosine similarity and best BM25 score any chunk gets, before any tuning."""
        bm25_scores, similarity = self._raw_scores(query)
        return float(similarity.max()), max(0.0, float(bm25_scores.max()))

    def _raw_scores(self, query: str) -> tuple[np.ndarray, np.ndarray]:
        """(BM25 score, cosine similarity) of every chunk, in corpus order."""
        bm25 = np.asarray(self._bm25.get_scores(tokenize(query)), dtype=np.float64)
        by_row = self.embeddings @ np.asarray(self.embedder.embed_query(query), np.float32)
        return bm25, np.maximum.reduceat(by_row, self._first_row)

    def _topic_ids(self, query: str, similarity: np.ndarray, allowed: np.ndarray) -> list[str]:
        """The topic map's provisions, each as its chunk most similar to the question."""
        best: dict[str, int] = {}
        for i, chunk in enumerate(self.chunks):
            unit = self._unit_of[chunk.chunk_id]
            if allowed[i] and (unit not in best or similarity[i] > similarity[best[unit]]):
                best[unit] = i
        return [self.chunks[best[u]].chunk_id for u in topic_ranking(query) if u in best]

    def _weight(self, chunk_id: str) -> float:
        return self.template_weight if self._unit_of[chunk_id] in self.template_units else 1.0

    def _capped(self, order: list[str]) -> list[str]:
        if self.max_per_provision is None:
            return order
        kept: list[str] = []
        seen: Counter[str] = Counter()
        for chunk_id in order:
            unit = self._unit_of[chunk_id]
            if seen[unit] < self.max_per_provision:
                seen[unit] += 1
                kept.append(chunk_id)
        return kept

    def _top(self, scores: np.ndarray, mask: np.ndarray) -> list[str]:
        """Ids of the best ``candidates`` chunks under ``mask``; ties keep corpus order."""
        indexes = np.flatnonzero(mask)
        best = indexes[np.argsort(-scores[indexes], kind="stable")][: self.candidates]
        return [self.chunks[i].chunk_id for i in best]
