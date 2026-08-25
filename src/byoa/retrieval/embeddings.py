"""Embeddings: provider abstraction + deterministic local embedder.

``EmbeddingProvider`` is the seam real systems fill with an API model.
``HashingEmbedder`` implements it locally with zero dependencies — honest
about its limits: it captures word-form similarity via character n-grams,
NOT meaning. ``OpenAICompatEmbedder`` targets any /embeddings endpoint when
you configure a provider (never required for tests/CI).
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import urllib.request
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

from .bm25 import SearchHit
from .chunking import Chunk

_WORD_RE = re.compile(r"[a-z0-9]+")


class EmbeddingProvider(Protocol):
    name: str
    dim: int

    def embed_batch(self, texts: list[str]) -> list[list[float]]: ...

    def embed(self, text: str) -> list[float]:
        # Default convenience on top of the batch API.
        ...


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
    name: str = "hashing-ngrams"

    def embed_batch(self, texts: list[str]) -> list[list[float]]:
        vectors = [[0.0] * self.dim for _ in texts]
        for vector, text in zip(vectors, texts, strict=True):
            for gram in _char_ngrams(text, self.ngram_size):
                vector[_bucket(gram, self.dim)] += 1.0
            norm = math.sqrt(sum(v * v for v in vector))
            if norm > 0:
                for i in range(self.dim):
                    vector[i] /= norm
        return vectors

    def embed(self, text: str) -> list[float]:
        return self.embed_batch([text])[0]


@dataclass
class OpenAICompatEmbedder:
    """Calls POST {base_url}/embeddings. Opt-in network usage only."""

    api_key: str
    base_url: str
    model: str
    dim: int = 1536
    name: str = "openai-compat"
    timeout_s: float = 60.0

    def embed_batch(self, texts: list[str]) -> list[list[float]]:
        request = urllib.request.Request(
            f"{self.base_url.rstrip('/')}/embeddings",
            data=json.dumps({"model": self.model, "input": texts}).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.api_key}",
            },
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=self.timeout_s) as response:
            payload = json.loads(response.read().decode("utf-8"))
        try:
            embeddings = [item["embedding"] for item in payload["data"]]
        except (KeyError, TypeError) as exc:
            raise ValueError(f"malformed embedding response: {payload!r:.200}") from exc
        self.dim = len(embeddings[0]) if embeddings else self.dim
        return embeddings

    def embed(self, text: str) -> list[float]:
        return self.embed_batch([text])[0]


def cosine_similarity(a: list[float], b: list[float]) -> float:
    if len(a) != len(b):
        raise ValueError("vectors must have equal length")
    return sum(x * y for x, y in zip(a, b, strict=True))


Embedder = EmbeddingProvider  # backwards-compatible alias
MetadataFilter = Callable[[Mapping[str, str]], bool]


@dataclass
class EmbeddingIndex:
    """Flat exact-search vector index with metadata filtering + persistence.

    Flat search is O(N) per query — perfect up to tens of thousands of
    chunks and ideal for teaching. Production corpora switch to ANN indexes
    (HNSW/IVF); the *interface* here matches what those provide.
    """

    embedder: EmbeddingProvider
    _chunks: list[Chunk] = field(default_factory=list)
    _vectors: list[list[float]] = field(default_factory=list)

    def add_documents(self, docs: dict[str, str]) -> None:
        from .chunking import chunk_documents as _legacy_chunk

        for chunk in _legacy_chunk(docs):
            self.add_chunk(chunk)

    def add_chunks(self, chunks: list[Chunk]) -> None:
        vectors = self.embedder.embed_batch([c.text for c in chunks])
        self._chunks.extend(chunks)
        self._vectors.extend(vectors)

    def add_chunk(self, chunk: Chunk) -> None:
        self.add_chunks([chunk])

    def save(self, path: Path) -> None:
        payload = {
            "embedder": {"name": self.embedder.name, "dim": self.embedder.dim},
            "chunks": [
                {
                    "doc_id": c.doc_id,
                    "index": c.index,
                    "text": c.text,
                    "start": c.start,
                    "end": c.end,
                    "heading": c.heading,
                    "metadata": c.metadata,
                }
                for c in self._chunks
            ],
            "vectors": self._vectors,
        }
        path.write_text(json.dumps(payload), encoding="utf-8")

    @classmethod
    def load(cls, path: Path, *, embedder: EmbeddingProvider) -> EmbeddingIndex:
        payload = json.loads(path.read_text(encoding="utf-8"))
        index = cls(embedder=embedder)
        for chunk_data, vector in zip(payload["chunks"], payload["vectors"], strict=True):
            index._chunks.append(Chunk(**chunk_data))
            index._vectors.append(vector)
        return index

    def __len__(self) -> int:
        return len(self._chunks)

    def search(
        self,
        query: str,
        *,
        k: int = 5,
        filter: MetadataFilter | None = None,  # noqa: A002 - matches sklearn style
    ) -> list[SearchHit]:
        query_vector = self.embedder.embed(query)
        scored: list[tuple[int, float]] = []
        for position, vector in enumerate(self._vectors):
            chunk = self._chunks[position]
            if filter is not None and not filter(chunk.metadata):
                continue
            scored.append((position, cosine_similarity(query_vector, vector)))
        scored.sort(key=lambda pair: (-pair[1], pair[0]))
        return [
            SearchHit(chunk=self._chunks[position], score=score)
            for position, score in scored[:k]
            if score > 0
        ]



__all__ = [
    "Embedder",
    "EmbeddingIndex",
    "EmbeddingProvider",
    "HashingEmbedder",
    "OpenAICompatEmbedder",
    "cosine_similarity",
]
