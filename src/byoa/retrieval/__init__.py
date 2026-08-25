"""Retrieval / RAG built from scratch: chunking, BM25, embeddings, eval."""

from .bm25 import BM25Index, SearchHit, tokenize
from .chunking import Chunk, chunk_by_headings, chunk_documents, chunk_recursive, chunk_text
from .documents import Document
from .embeddings import Embedder, EmbeddingIndex, HashingEmbedder, cosine_similarity
from .eval import (
    QueryMetrics,
    RelevanceCase,
    evaluate,
    make_index_from_chunks,
    mean_reciprocal_rank,
)
from .fusion import HybridRetriever, reciprocal_rank_fusion
from .generation import GroundedAnswer, GroundedAnswerer
from .ingest import Ingestor, IngestReport, html_to_text
from .metrics import hit_rate_at_k, mrr, ndcg_at_k, precision_at_k, recall_at_k
from .pipeline import (
    Evidence,
    PackedContext,
    QueryProcessor,
    dedupe_hits,
    jaccard_shingles,
    make_hyde_transformer,
    make_multi_query_transformer,
    normalize_query,
    pack_context,
)
from .rag import RagConfig, RagPipeline
from .rerank import LexicalOverlapReranker, LLMReranker, NoopReranker

__all__ = [
    "BM25Index",
    "Document",
    "Evidence",
    "GroundedAnswer",
    "GroundedAnswerer",
    "HybridRetriever",
    "IngestReport",
    "Ingestor",
    "LLMReranker",
    "LexicalOverlapReranker",
    "NoopReranker",
    "PackedContext",
    "QueryProcessor",
    "RagConfig",
    "RagPipeline",
    "chunk_by_headings",
    "chunk_recursive",
    "dedupe_hits",
    "hit_rate_at_k",
    "html_to_text",
    "jaccard_shingles",
    "make_hyde_transformer",
    "make_multi_query_transformer",
    "mrr",
    "ndcg_at_k",
    "normalize_query",
    "pack_context",
    "precision_at_k",
    "recall_at_k",
    "reciprocal_rank_fusion",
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
