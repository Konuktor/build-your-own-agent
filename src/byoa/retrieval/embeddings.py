"""Embedding-based retrieval without any external service.

``HashingEmbedder`` maps text to a fixed-size vector by hashing character
n-grams into buckets (the "hashing trick"). It is deterministic, dependency-
free, and captures lexical similarity — good enough to *teach the pipeline*
(embed -> index -> cosine search) and to test it. Swap in a real embedding
model behind the same ``Embedder`` protocol for production quality.
"""

from __future__ import annotations

import hashlib
import math
import re
from dataclasses import dataclass, field
from typing import Protocol

from .bm25 import SearchHit
from .chunking import Chunk, chunk_documents

_WORD_RE = re.compile(r"[a-z0-9]+")


class Embedder(Protocol):
    dim: int

    def embed(self, text: str) -> list[float]: ...


def _char_ngrams(text: str, n: int) -> list[str]:
    words = _WORD_RE.findall(text.lower())
    grams: list[str] = []
    for word in words:
        padded = f"^{word}$"
        if len(padded) <= n:
            grams.append(padded)
        else:
            grams.extend(padded[i : i + n] for i in range(len(padded) - n + 1))
    return grams


def _bucket(gram: str, dim: int) -> int:
    digest = hashlib.md5(gram.encode("utf-8")).digest()
    return int.from_bytes(digest[:4], "little") % dim


@dataclass
class HashingEmbedder:
    """Deterministic bag-of-ngrams embedding via feature hashing."""

    dim: int = 512
    ngram_size: int = 3

    @property
    def dimension(self) -> int:
        return self.dim

    def embed(self, text: str) -> list[float]:
        vector = [0.0] * self.dim
        for gram in _char_ngrams(text, self.ngram_size):
            vector[_bucket(gram, self.dim)] += 1.0
        norm = math.sqrt(sum(v * v for v in vector))
        if norm > 0:
            vector = [v / norm for v in vector]
        return vector


def cosine_similarity(a: list[float], b: list[float]) -> float:
    if len(a) != len(b):
        raise ValueError("vectors must have equal length")
    return sum(x * y for x, y in zip(a, b, strict=True))


@dataclass
class EmbeddingIndex:
    """Flat (brute-force) vector index: fine for thousands of chunks."""

    embedder: Embedder
    _chunks: list[Chunk] = field(default_factory=list)
    _vectors: list[list[float]] = field(default_factory=list)

    def add_documents(self, docs: dict[str, str]) -> None:
        for chunk in chunk_documents(docs):
            self.add_chunk(chunk)

    def add_chunk(self, chunk: Chunk) -> None:
        self._chunks.append(chunk)
        self._vectors.append(self.embedder.embed(chunk.text))

    def search(self, query: str, *, k: int = 5) -> list[SearchHit]:
        query_vector = self.embedder.embed(query)
        scored = [
            SearchHit(chunk=chunk, score=cosine_similarity(query_vector, vector))
            for chunk, vector in zip(self._chunks, self._vectors, strict=True)
        ]
        scored.sort(key=lambda hit: (-hit.score, hit.chunk.doc_id, hit.chunk.index))
        return [hit for hit in scored[:k] if hit.score > 0]

    def __len__(self) -> int:
        return len(self._chunks)
