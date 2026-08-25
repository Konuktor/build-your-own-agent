"""Rerankers: a second-stage scorer over retrieval candidates.

Pipeline shape taught here:

    N corpus chunks → top-K retrieval candidates → reranker → top-k evidence

Separation matters: retrieval optimizes recall cheaply; reranking spends
more compute per item on precision. Both stages are swappable.
"""

from __future__ import annotations

import json
import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from .bm25 import SearchHit, tokenize
from .chunking import Chunk


class Reranker:
    """Protocol: reorder scored candidates; may drop weak ones."""

    name: str = "reranker"

    def rerank(self, query: str, hits: Sequence[SearchHit], *, keep: int = 5) -> list[SearchHit]:
        raise NotImplementedError


@dataclass
class NoopReranker(Reranker):
    """Baseline: trust the retriever's ordering."""

    name: str = "noop"

    def rerank(self, query: str, hits: Sequence[SearchHit], *, keep: int = 5) -> list[SearchHit]:
        _ = query
        return list(hits[:keep])


@dataclass
class LexicalOverlapReranker(Reranker):
    """Deterministic baseline: fraction of query terms present in the chunk.

    Better than nothing when the retriever scores are not comparable across
    sources (e.g., after fusing BM25 and dense ranks), but it is still
    lexical — it cannot recognize paraphrase.
    """

    name: str = "lexical-overlap"

    def rerank(self, query: str, hits: Sequence[SearchHit], *, keep: int = 5) -> list[SearchHit]:
        query_terms = set(tokenize(query))
        scored: list[tuple[float, int, SearchHit]] = []
        for position, hit in enumerate(hits):
            chunk_terms = set(tokenize(hit.chunk.text))
            overlap = len(query_terms & chunk_terms) / max(len(query_terms), 1)
            scored.append((overlap, position, hit))
        scored.sort(key=lambda triple: (-triple[0], triple[1]))
        return [
            SearchHit(chunk=hit.chunk, score=overlap)
            for overlap, _position, hit in scored[:keep]
            if overlap > 0 or True
        ][:keep]


@dataclass
class LLMReranker(Reranker):
    """Model-scored relevance (0-10 per passage). Deterministic under FakeLLM;
    costs one call per rerank in production."""

    llm: Any
    name: str = "llm"

    def rerank(self, query: str, hits: Sequence[SearchHit], *, keep: int = 5) -> list[SearchHit]:
        from byoa.llm import Message  # local import keeps module dependency-light

        listing = "\n\n".join(
            f"[{position}] {hit.chunk.text[:400]}" for position, hit in enumerate(hits)
        )
        prompt = (
            "Rate how relevant each numbered passage is to the query on a 0-10 "
            "scale. Reply with ONLY a JSON array of numbers, e.g. [7, 0, 3].\n"
            f"Query: {query}\n\nPassages:\n{listing}"
        )
        response = self.llm.complete([Message(role="user", content=prompt)])
        text = response.message.text()
        match = re.search(r"\[[\s\S]*?\]", text)
        if not match:
            return list(hits)[:keep]
        try:
            scores = json.loads(match.group(0))
        except json.JSONDecodeError:
            return list(hits)[:keep]
        rescored: list[SearchHit] = []
        for position, hit in enumerate(hits):
            raw_score = scores[position] if position < len(scores) else 0
            try:
                value = float(raw_score) / 10.0
            except (TypeError, ValueError):
                value = 0.0
            rescored.append(SearchHit(chunk=hit.chunk, score=value))
        rescored.sort(key=lambda h: (-h.score, h.chunk.doc_id, h.chunk.index))
        return rescored[:keep]


__all__ = ["Chunk", "LLMReranker", "LexicalOverlapReranker", "NoopReranker", "Reranker"]
