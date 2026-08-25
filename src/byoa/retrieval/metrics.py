"""Retrieval evaluation metrics — the standard set, implemented from scratch.

All take a ranking of chunk ids plus graded relevance judgments.

- relevant: set of ids counted as relevant (binary metrics)
- graded:   dict id -> gain (0..3 typical) for nDCG
"""

from __future__ import annotations

import math
from collections.abc import Sequence


def recall_at_k(ranked: Sequence[str], relevant: set[str], k: int) -> float:
    if not relevant:
        return 0.0
    top = set(ranked[:k])
    return len(top & relevant) / len(relevant)


def precision_at_k(ranked: Sequence[str], relevant: set[str], k: int) -> float:
    if k <= 0:
        return 0.0
    top = ranked[:k]
    return sum(1 for item in top if item in relevant) / k


def hit_rate_at_k(ranked: Sequence[str], relevant: set[str], k: int) -> float:
    return 1.0 if any(item in relevant for item in ranked[:k]) else 0.0


def reciprocal_rank(ranked: Sequence[str], relevant: set[str]) -> float:
    for position, item in enumerate(ranked, start=1):
        if item in relevant:
            return 1.0 / position
    return 0.0


def mrr(rankings: Sequence[Sequence[str]], relevant_sets: Sequence[set[str]]) -> float:
    if not rankings:
        return 0.0
    total = sum(reciprocal_rank(r, rel) for r, rel in zip(rankings, relevant_sets, strict=True))
    return total / len(rankings)


def dcg(gains: Sequence[float]) -> float:
    return sum(gain / math.log2(position + 1) for position, gain in enumerate(gains, start=1))


def ndcg_at_k(ranked: Sequence[str], graded: dict[str, float], k: int) -> float:
    gains = [float(graded.get(item, 0.0)) for item in ranked[:k]]
    ideal = sorted(graded.values(), reverse=True)[:k]
    denominator = dcg([float(g) for g in ideal])
    if denominator == 0.0:
        return 0.0
    return dcg(gains) / denominator


__all__ = [
    "dcg",
    "hit_rate_at_k",
    "mrr",
    "ndcg_at_k",
    "precision_at_k",
    "recall_at_k",
    "reciprocal_rank",
]
