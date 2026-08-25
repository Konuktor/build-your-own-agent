"""Hybrid retrieval: Reciprocal Rank Fusion over sparse + dense rankings.

RRF score for a document is sum over rankings of 1 / (k + rank). It needs no
score calibration between heterogeneous scorers — only orderings — which is
exactly why real systems use it.

Honest expectations: hybrid wins when the two retrievers make *different*
mistakes. When BM25 already nails a query, dense input can only dilute; the
tests include such counterexamples.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass

from .bm25 import BM25Index
from .chunking import Chunk
from .embeddings import EmbeddingIndex

FusionInput = Sequence[Sequence[Chunk]]


def reciprocal_rank_fusion(
    rankings: FusionInput,
    *,
    k: int = 60,
    limit: int = 10,
) -> list[tuple[Chunk, float]]:
    scores: dict[str, float] = {}
    first_chunk: dict[str, Chunk] = {}
    for ranking in rankings:
        for position, chunk in enumerate(ranking):
            key = chunk.chunk_id
            scores[key] = scores.get(key, 0.0) + 1.0 / (k + position + 1)
            first_chunk.setdefault(key, chunk)
    ordered = sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))
    return [(first_chunk[key], score) for key, score in ordered[:limit]]


@dataclass
class HybridRetriever:
    """BM25 ∪ dense with RRF. Both indexes must be fed the same chunks."""

    bm25: BM25Index
    dense: EmbeddingIndex
    candidate_k: int = 20

    def search(
        self,
        query: str,
        *,
        k: int = 5,
        filter: Callable[[object], bool] | None = None,  # noqa: A002
    ) -> list[tuple[Chunk, float]]:
        sparse_hits = self.bm25.search(query, k=self.candidate_k)
        dense_hits = self.dense.search(query, k=self.candidate_k)
        if filter is not None:
            sparse_hits = [h for h in sparse_hits if filter(h.chunk.metadata)]
            dense_hits = [h for h in dense_hits if filter(h.chunk.metadata)]
        fused = reciprocal_rank_fusion(
            [[hit.chunk for hit in sparse_hits], [hit.chunk for hit in dense_hits]],
            limit=k,
        )
        return fused


__all__ = ["HybridRetriever", "reciprocal_rank_fusion"]
