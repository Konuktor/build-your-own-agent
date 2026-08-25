"""RagPipeline: the complete retrieval-augmented generation flow.

    ingest → chunk → index (sparse + dense) → query transforms →
    retrieve (hybrid or single) → fuse (RRF) → rerank → pack → generate
    (grounded, citation-validated, abstaining)

Every stage is swappable; defaults form the honest teaching baseline.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .bm25 import BM25Index, SearchHit, tokenize
from .chunking import Chunk, chunk_by_headings, chunk_recursive, chunk_text
from .documents import Document
from .embeddings import EmbeddingIndex, EmbeddingProvider, HashingEmbedder
from .generation import GroundedAnswer, GroundedAnswerer
from .ingest import Ingestor
from .pipeline import PackedContext, QueryProcessor, pack_context
from .rerank import LLMReranker, NoopReranker


@dataclass
class RagConfig:
    chunker: str = "paragraph"  # "paragraph" | "headings" | "recursive"
    chunk_size: int = 800
    chunk_overlap: int = 100
    retriever: str = "bm25"  # "bm25" | "dense" | "hybrid"
    candidate_k: int = 20
    final_k: int = 6
    reranker: str = "noop"  # "noop" | "lexical" | "llm"
    char_budget: int = 4000
    embedder_dim: int = 512

    def validate(self) -> None:
        if self.chunker not in {"paragraph", "headings", "recursive"}:
            raise ValueError(f"unknown chunker {self.chunker!r}")
        if self.retriever not in {"bm25", "dense", "hybrid"}:
            raise ValueError(f"unknown retriever {self.retriever!r}")


@dataclass
class RagResult:
    answer: GroundedAnswer
    packed: PackedContext
    candidates: list[SearchHit]
    queries_sent: list[str]


class RagPipeline:
    def __init__(
        self,
        llm: Any,
        *,
        config: RagConfig | None = None,
        embedder: EmbeddingProvider | None = None,
        query_transforms: list[Callable[[str], str | list[str]]] | None = None,
    ) -> None:
        self.config = config or RagConfig()
        self.config.validate()
        self.llm = llm
        self.embedder = embedder or HashingEmbedder(dim=self.config.embedder_dim)
        self.bm25 = BM25Index()
        self.dense = EmbeddingIndex(embedder=self.embedder)
        self.documents: dict[str, Document] = {}
        self.query_processor = QueryProcessor(transforms=query_transforms or [])

        if self.config.retriever in {"dense", "hybrid"} and isinstance(
            self.embedder, HashingEmbedder
        ):
            pass  # hashing is fine offline; real deployments swap providers

        self.reranker: Any
        if self.config.reranker == "llm":
            self.reranker = LLMReranker(self.llm)
        elif self.config.reranker == "lexical":
            from .rerank import LexicalOverlapReranker

            self.reranker = LexicalOverlapReranker()
        else:
            self.reranker = NoopReranker()

    # -- indexing -------------------------------------------------------------

    def add_document(self, document: Document) -> list[Chunk]:
        self.documents[document.doc_id] = document
        chunks = self._chunk(document.content, doc_id=document.doc_id,
                             metadata={"title": document.title} | document.metadata)
        for chunk in chunks:
            self.bm25.add_chunk(chunk)
        self.dense.add_chunks(chunks)
        return chunks

    def add_documents(self, documents: list[Document]) -> int:
        total = 0
        for document in documents:
            total += len(self.add_document(document))
        return total

    def _chunk(self, text: str, *, doc_id: str, metadata: dict[str, str]) -> list[Chunk]:
        cfg = self.config
        if cfg.chunker == "headings":
            return chunk_by_headings(doc_id, text, max_size=cfg.chunk_size, metadata=metadata)
        if cfg.chunker == "recursive":
            return chunk_recursive(doc_id, text, size=cfg.chunk_size, metadata=metadata)
        return chunk_text(doc_id, text, size=cfg.chunk_size, overlap=cfg.chunk_overlap,
                          metadata=metadata)

    def ingest_path(self, target: Path) -> int:
        report = Ingestor().ingest(target)
        if report.errors:
            raise ValueError("; ".join(report.errors[:3]))
        return self.add_documents(report.documents)

    # -- retrieval ------------------------------------------------------------

    def _retrieve_one(self, query: str) -> list[SearchHit]:
        cfg = self.config
        if cfg.retriever == "dense":
            return self.dense.search(query, k=cfg.candidate_k)
        if cfg.retriever == "hybrid":
            from .fusion import HybridRetriever

            hybrid = HybridRetriever(bm25=self.bm25, dense=self.dense,
                                     candidate_k=cfg.candidate_k)
            fused = hybrid.search(query, k=cfg.candidate_k)
            return [SearchHit(chunk=chunk, score=score) for chunk, score in fused]
        return self.bm25.search(query, k=cfg.candidate_k)

    def _merge_variant_hits(self, variant_hits: list[list[SearchHit]]) -> list[SearchHit]:
        from .fusion import reciprocal_rank_fusion

        rankings = [[h.chunk for h in hits] for hits in variant_hits]
        fused = reciprocal_rank_fusion(rankings, limit=self.config.candidate_k)
        return [SearchHit(chunk=chunk, score=score) for chunk, score in fused]

    # -- full run ---------------------------------------------------------------

    def ask(self, question: str) -> RagResult:
        queries = self.query_processor.process(question)
        variant_hits = [self._retrieve_one(q) for q in queries]
        merged = (
            self._merge_variant_hits(variant_hits)
            if len(variant_hits) > 1
            else variant_hits[0]
        )

        reranked = self.reranker.rerank(queries[0], merged, keep=self.config.final_k)
        packed = pack_context(reranked, char_budget=self.config.char_budget)
        answer = GroundedAnswerer(self.llm).answer(queries[0], packed)

        return RagResult(
            answer=answer,
            packed=packed,
            candidates=merged,
            queries_sent=queries,
        )


__all__ = ["RagConfig", "RagPipeline", "RagResult", "tokenize"]
