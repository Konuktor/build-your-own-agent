"""Retrieval evaluation on labeled fixtures: precision@k and MRR.

The corpus and query relevance judgments live in ``fixtures`` so results are
deterministic and the *failure modes* are visible in tests: vocabulary
mismatch, chunk-boundary loss, and the effect of overlap.
"""

from __future__ import annotations

from dataclasses import dataclass

from .bm25 import BM25Index
from .chunking import Chunk


@dataclass(frozen=True)
class RelevanceCase:
    """One labeled query: which (doc_id, chunk_index) pairs are relevant."""

    query: str
    relevant: set[tuple[str, int]]  # empty set means "expect no good hit"


@dataclass
class QueryMetrics:
    query: str
    precision_at_k: float
    reciprocal_rank: float
    hits: list[str]

    def render(self) -> str:
        return (
            f"{self.query!r}: p@k={self.precision_at_k:.2f} rr={self.reciprocal_rank:.2f}"
            f" hits={self.hits[:3]}"
        )


def evaluate(
    index: BM25Index,
    cases: list[RelevanceCase],
    *,
    k: int = 3,
) -> list[QueryMetrics]:
    metrics: list[QueryMetrics] = []
    for case in cases:
        hits = index.search(case.query, k=k)
        returned = {(h.chunk.doc_id, h.chunk.index) for h in hits}
        relevant_returned = returned & case.relevant if case.relevant else set()
        precision = len(relevant_returned) / k
        reciprocal = 0.0
        for rank, hit in enumerate(hits, start=1):
            if (hit.chunk.doc_id, hit.chunk.index) in case.relevant:
                reciprocal = 1.0 / rank
                break
        metrics.append(
            QueryMetrics(
                query=case.query,
                precision_at_k=precision,
                reciprocal_rank=reciprocal,
                hits=[f"{h.chunk.doc_id}:{h.chunk.index}" for h in hits],
            )
        )
    return metrics


def mean_reciprocal_rank(metrics: list[QueryMetrics]) -> float:
    if not metrics:
        return 0.0
    return sum(m.reciprocal_rank for m in metrics) / len(metrics)


def make_index_from_chunks(chunks: list[Chunk]) -> BM25Index:
    index = BM25Index()
    for chunk in chunks:
        index.add_chunk(chunk)
    return index
