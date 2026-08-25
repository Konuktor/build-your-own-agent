"""Retrieval / RAG built from scratch: chunking, BM25, embeddings, eval."""

from .bm25 import BM25Index, SearchHit, tokenize
from .chunking import Chunk, chunk_documents, chunk_text
from .embeddings import Embedder, EmbeddingIndex, HashingEmbedder, cosine_similarity
from .eval import (
    QueryMetrics,
    RelevanceCase,
    evaluate,
    make_index_from_chunks,
    mean_reciprocal_rank,
)

__all__ = [
    "BM25Index",
    "Chunk",
    "EmbeddingIndex",
    "Embedder",
    "HashingEmbedder",
    "QueryMetrics",
    "RelevanceCase",
    "SearchHit",
    "chunk_documents",
    "chunk_text",
    "cosine_similarity",
    "evaluate",
    "make_index_from_chunks",
    "mean_reciprocal_rank",
    "tokenize",
]
