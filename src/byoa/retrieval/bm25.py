"""BM25 ranking implemented from scratch (~60 lines).

score(query, doc) = sum over query terms of
    idf(term) * tf(term, doc) * (k1 + 1)
    / (tf + k1 * (1 - b + b * |doc| / avgdl))

where idf uses the standard BM25+ formulation:
    idf(term) = ln(1 + (N - df + 0.5) / (df + 0.5))

If this formula feels opaque, read it as three intuitions:
- more term occurrences help, but with diminishing returns (the k1 saturation),
- long documents dilute matches (the b normalization by document length),
- rare terms are worth more than common ones (idf).
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field

from .chunking import Chunk, chunk_documents

_TOKEN_RE = re.compile(r"[a-z0-9_]+")


def tokenize(text: str) -> list[str]:
    return _TOKEN_RE.findall(text.lower())


@dataclass
class SearchHit:
    chunk: Chunk
    score: float


@dataclass
class BM25Index:
    k1: float = 1.5
    b: float = 0.75
    _chunks: list[Chunk] = field(default_factory=list)
    _term_freqs: list[dict[str, int]] = field(default_factory=list)
    _doc_freqs: dict[str, int] = field(default_factory=dict)
    _doc_lengths: list[int] = field(default_factory=list)

    def __init__(self, *, k1: float = 1.5, b: float = 0.75) -> None:
        self.k1 = k1
        self.b = b
        self._chunks = []
        self._term_freqs = []
        self._doc_freqs = {}
        self._doc_lengths = []

    @classmethod
    def from_documents(cls, docs: dict[str, str], **kwargs: float) -> BM25Index:
        index = cls(**kwargs)  # type: ignore[arg-type]
        index.add_documents(docs)
        return index

    def add_documents(self, docs: dict[str, str]) -> None:
        for chunk in chunk_documents(docs):
            self._add_chunk(chunk)

    def add_chunk(self, chunk: Chunk) -> None:
        self._add_chunk(chunk)

    def _add_chunk(self, chunk: Chunk) -> None:
        tokens = tokenize(chunk.text)
        counts: dict[str, int] = {}
        for token in tokens:
            counts[token] = counts.get(token, 0) + 1
        self._chunks.append(chunk)
        self._term_freqs.append(counts)
        self._doc_lengths.append(len(tokens))
        for term in counts:
            self._doc_freqs[term] = self._doc_freqs.get(term, 0) + 1

    def _idf(self, term: str) -> float:
        n = len(self._chunks)
        df = self._doc_freqs.get(term, 0)
        return math.log(1 + (n - df + 0.5) / (df + 0.5))

    def _avgdl(self) -> float:
        return (sum(self._doc_lengths) / len(self._doc_lengths)) if self._doc_lengths else 0.0

    def search(self, query: str, *, k: int = 5) -> list[SearchHit]:
        if not self._chunks:
            return []
        avgdl = self._avgdl()
        query_terms = tokenize(query)
        scores = [0.0] * len(self._chunks)

        for position, counts in enumerate(self._term_freqs):
            length_norm = 1 - self.b + self.b * (self._doc_lengths[position] / avgdl)
            for term in query_terms:
                tf = counts.get(term, 0)
                if tf == 0:
                    continue
                denom = tf + self.k1 * length_norm
                scores[position] += self._idf(term) * tf * (self.k1 + 1) / denom

        hits = [
            SearchHit(chunk=self._chunks[i], score=scores[i])
            for i in sorted(range(len(scores)), key=lambda j: (-scores[j], j))
            if scores[i] > 0.0
        ]
        return hits[:k]

    def __len__(self) -> int:
        return len(self._chunks)
