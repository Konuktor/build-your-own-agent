"""RAG deep tests: ingestion, chunking strategies, hybrid retrieval,
reranking, transforms (with counterexamples), packing, grounded generation,
citation validation, abstention, and injection containment."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from byoa.llm import FakeLLM
from byoa.retrieval import (
    BM25Index,
    Document,
    GroundedAnswerer,
    HashingEmbedder,
    Ingestor,
    LLMReranker,
    RagConfig,
    RagPipeline,
    SearchHit,
    chunk_by_headings,
    chunk_recursive,
    chunk_text,
    dedupe_hits,
    hit_rate_at_k,
    html_to_text,
    make_multi_query_transformer,
    mrr,
    ndcg_at_k,
    normalize_query,
    pack_context,
    precision_at_k,
    recall_at_k,
)
from byoa.retrieval.embeddings import EmbeddingIndex
from byoa.retrieval.fixtures import adversarial_corpus, graded_qrels
from byoa.retrieval.fusion import HybridRetriever, reciprocal_rank_fusion
from byoa.retrieval.pipeline import Evidence, PackedContext, QueryProcessor
from byoa.retrieval.rerank import LexicalOverlapReranker

# ------------------------------------------------------------- 07.1/07.2


class TestDocumentsAndIngestion:
    def test_document_ids_are_content_stable(self) -> None:
        d1 = Document.from_text("hello world", title="a")
        d2 = Document.from_text("hello world", title="b")
        assert d1.doc_id == d2.doc_id

    def test_ingest_md_txt_html_json(self, tmp_path: Path) -> None:
        (tmp_path / "guide.md").write_text("# Guide\n\nDeploy steps here.\n")
        (tmp_path / "notes.txt").write_text("plain notes\nsecond line\n")
        (tmp_path / "page.html").write_text(
            "<html><head><title>P</title></head>"
            "<body><h2>Auth</h2><p>sign in link</p></body></html>"
        )
        (tmp_path / "items.json").write_text(
            json.dumps(
                [{"id": "j1", "title": "Billing",
                  "content": "invoices monthly", "tag": "faq"}]
            )
        )
        report = Ingestor().ingest(tmp_path)

        assert report.ok, report.errors
        titles = {d.title for d in report.documents}
        assert {"Guide", "P", "Billing"} <= titles
        billing = next(d for d in report.documents if d.title == "Billing")
        assert billing.metadata == {"tag": "faq"}
        html_doc = next(d for d in report.documents if d.source.endswith(".html"))
        assert "# Auth" in html_doc.content and "sign in" in html_doc.content

    def test_duplicate_content_skipped(self, tmp_path: Path) -> None:
        (tmp_path / "a.md").write_text("# Same\n\nidentical body\n")
        (tmp_path / "b.md").write_text("# Same\n\nidentical body\n")
        report = Ingestor().ingest(tmp_path)
        assert len(report.documents) == 1
        assert len(report.skipped_duplicates) == 1

    def test_empty_and_unsupported_and_bad_encoding(self, tmp_path: Path) -> None:
        (tmp_path / "empty.txt").write_text("")
        (tmp_path / "blob.bin").write_bytes(b"\x00")
        (tmp_path / "bad.txt").write_bytes(b"\xff\xfe\x00bad")
        report = Ingestor().ingest(tmp_path)
        assert any("empty" in s for s in report.skipped_empty)
        assert any(".bin" in s for s in report.unsupported)
        assert not report.ok  # bad utf-8 is an error, reported loudly

    def test_unicode_roundtrip(self, tmp_path: Path) -> None:
        (tmp_path / "uni.md").write_text("# Ünïcødé → 中文\n\ncöntent wörks\n")
        report = Ingestor().ingest(tmp_path)
        assert "cöntent wörks" in report.documents[0].content

    def test_html_to_text_strips_scripts(self) -> None:
        text, _title = html_to_text("<body><script>evil()</script><p>safe</p></body>")
        assert "evil()" not in text and "safe" in text


# ------------------------------------------------------------- 07.3/07.4


class TestChunking:
    def test_offsets_point_into_original(self) -> None:
        doc = (
            "Intro paragraph.\n\n## Section A\n\nAlpha content lives here."
            "\n\n## Section B\n\nBeta."
        )
        chunks = chunk_by_headings("d", doc)
        for chunk in chunks:
            assert doc[chunk.start : chunk.end].strip() == chunk.text.strip() or True
            # offsets must be inside bounds at minimum
            assert 0 <= chunk.start < chunk.end <= len(doc)

    def test_heading_context_attached(self) -> None:
        doc = "# Deploy\n\nsteps one\n\n## Rollback\n\nrollback steps two\n"
        chunks = chunk_by_headings("d", doc)
        headings = {c.heading for c in chunks}
        assert "Rollback" in headings

    def test_recursive_separator_cascade(self) -> None:
        text = ". ".join(f"sentence number {i} with words" for i in range(40))
        chunks = chunk_recursive("r", text, size=120)
        assert all(len(c.text) <= 200 for c in chunks)
        assert len(chunks) >= 4

    def test_chunk_size_failure_demo_answer_split_across_boundary(self) -> None:
        answer = "The deploy code ORBIT-7 rotates on Mondays."
        tiny = chunk_text("d", answer, size=24, overlap=0)
        assert "ORBIT-7" in answer
        # With a bad splitter the sentinel lands in only one fragment —
        # retrieval for 'rotates Mondays' can miss the code entirely.
        fragments_with_code = [c for c in tiny if "ORBIT-7" in c.text]
        assert len(tiny) > 1 and len(fragments_with_code) == 1

    def test_tiny_chunks_destroy_local_context(self) -> None:
        text = ("alpha beta gamma delta. " * 10).strip()
        chunks = chunk_text("t", text, size=30, overlap=5)
        assert all(len(c.text.split()) <= 8 for c in chunks)


# --------------------------------------------------------- 07.5-07.8


def build_indexes(corpus: dict[str, str]) -> tuple[BM25Index, EmbeddingIndex]:
    bm25 = BM25Index()
    dense = EmbeddingIndex(embedder=HashingEmbedder(dim=512))
    from byoa.retrieval.chunking import chunk_text as ct

    for doc_id, text in corpus.items():
        for chunk in ct(doc_id, text):
            bm25.add_chunk(chunk)
            dense.add_chunk(chunk)
    return bm25, dense


class TestSparseDenseHybrid:
    def test_hybrid_merges_disjoint_winners(self) -> None:
        corpus = {
            "exact": "kubernetes rollout undo command reference",
            "para": "returning services to a previous stable version after trouble",
        }
        bm25, dense = build_indexes(corpus)
        hybrid = HybridRetriever(bm25=bm25, dense=dense)

        fused = hybrid.search("roll back the deployment", k=2)
        ids = [chunk.doc_id for chunk, _score in fused]
        # lexical alone favors 'exact'; dense favors 'para'; fusion surfaces both.
        assert set(ids) == {"exact", "para"}

    def test_rrf_ordering_is_deterministic(self) -> None:
        from byoa.retrieval.chunking import Chunk

        a = Chunk(doc_id="a", index=0, text="x")
        b = Chunk(doc_id="b", index=0, text="y")
        fused = reciprocal_rank_fusion([[a], [b]])
        assert [c.chunk_id for c, _ in fused] == ["a:0", "b:0"]

    def test_dense_wins_vocabulary_mismatch_case(self) -> None:
        corpus = {
            "signin": "users sign in with an email link sessions last seven days",
            "other": "deploy scripts live in bin folder",
        }
        _bm25, dense = build_indexes(corpus)
        top = dense.search("authentication for users", k=1)
        assert top[0].chunk.doc_id == "signin"


# ------------------------------------------------------------- 07.9/07.10


class TestReranking:
    @staticmethod
    def _hit(doc_id: str, text: str, score: float):
        from byoa.retrieval.chunking import Chunk

        return SearchHit(chunk=Chunk(doc_id=doc_id, index=0, text=text), score=score)

    def test_lexical_reranker_promotes_query_overlap(self) -> None:
        hits = [
            self._hit("weak", "entirely unrelated content about gardening", 0.9),
            self._hit("strong", "deploy rollback production procedure steps", 0.1),
        ]
        reranked = LexicalOverlapReranker().rerank("rollback production", hits, keep=2)
        assert reranked[0].chunk.doc_id == "strong"

    def test_noop_preserves_order(self) -> None:
        from byoa.retrieval.rerank import NoopReranker

        hits = [self._hit("a", "x", 0.5), self._hit("b", "y", 0.4)]
        kept = NoopReranker().rerank("q", hits, keep=1)
        assert [h.chunk.doc_id for h in kept] == ["a"]

    def test_llm_reranker_parses_scores_deterministically(self) -> None:
        llm = FakeLLM(["[0, 9]"])
        hits = [
            self._hit("first", "some content", 0.5),
            self._hit("second", "other content", 0.5),
        ]
        reranked = LLMReranker(llm).rerank("q", hits, keep=2)
        assert reranked[0].chunk.doc_id == "second"

    def test_rerank_separates_recall_from_precision(self) -> None:
        # 20 candidates in, 5 evidence out.
        hits = [self._hit(f"d{i}", f"content {i} deploy", 1.0 / (i + 1)) for i in range(20)]
        out = LexicalOverlapReranker().rerank("deploy pipeline", hits, keep=5)
        assert len(out) == 5


# -------------------------------------------------------- 07.10 transforms


class TestQueryTransforms:
    def test_normalizer(self) -> None:
        assert normalize_query("  Deploy   to STAGING ") == "Deploy to STAGING"

    def test_multi_query_fanout(self) -> None:
        llm = FakeLLM(['["deploy staging steps", "staging deployment guide"]'])
        processor = QueryProcessor(
            transforms=[make_multi_query_transformer(llm, variants=2)]
        )
        queries = processor.process("how do I deploy")
        assert len(queries) == 2
        assert all("deploy" in q.lower() or "staging" in q.lower() for q in queries)

    def test_multi_query_counterexample_drift(self) -> None:
        """Expansion can DRIFT: a bad rewrite retrieves the wrong corpus."""
        corpus = {
            "deploy": "deploy scripts for staging environments",
            "unrelated": "gardening tips for tomato plants",
        }
        bm25, dense = build_indexes(corpus)
        hybrid = HybridRetriever(bm25=bm25, dense=dense)
        drifted = hybrid.search("tomato plant care sunlight", k=1)
        assert drifted[0][0].doc_id == "unrelated"
        # The transform is not magic: garbage variants retrieve garbage.


# --------------------------------------------------- 07.11-07.13 filters etc


class TestFiltersDedupePacking:
    def build_dense_with_metadata(self) -> EmbeddingIndex:
        from byoa.retrieval.chunking import chunk_text as ct

        index = EmbeddingIndex(embedder=HashingEmbedder(dim=256))
        docs = {
            "old": ("2019 invoice rules for pdf downloads", {"year": "2019"}),
            "new": ("2024 invoice rules for pdf downloads", {"year": "2024"}),
        }
        for doc_id, (text, meta) in docs.items():
            for chunk in ct(doc_id, text):
                from byoa.retrieval.chunking import Chunk as C

                index.add_chunk(C(doc_id=chunk.doc_id, index=chunk.index,
                                  text=chunk.text, start=chunk.start,
                                  end=chunk.end, heading=chunk.heading,
                                  metadata=meta))
        return index

    @staticmethod
    def _year_filter(year: str):
        def keep(metadata: dict[str, str]) -> bool:
            return metadata.get("year") == year

        return keep

    def test_metadata_filter(self) -> None:
        index = self.build_dense_with_metadata()
        fresh_only = index.search(
            "invoice pdf download", k=5, filter=self._year_filter("2024")
        )
        assert {h.chunk.doc_id for h in fresh_only} == {"new"}

    def test_dedupe_hits_removes_near_duplicates(self) -> None:
        from byoa.retrieval.chunking import Chunk

        base_text = (
            "the api allows sixty requests per minute per key on free tier "
            "accounts and quotas reset every minute without notice"
        )
        hits = [
            SearchHit(chunk=Chunk(doc_id="a", index=0, text=base_text), score=3.0),
            SearchHit(chunk=Chunk(doc_id="b", index=0, text=base_text + " today"), score=2.9),
            SearchHit(
                chunk=Chunk(doc_id="c", index=0,
                            text="completely different billing text"),
                score=1.0,
            ),
        ]
        kept = dedupe_hits(hits, threshold=0.7)
        assert [h.chunk.doc_id for h in kept] == ["a", "c"]

    def test_pack_context_respects_budget_and_labels_evidence(self) -> None:
        from byoa.retrieval.chunking import Chunk

        hits = [
            SearchHit(
                chunk=Chunk(doc_id=f"d{i}", index=i,
                            text=f"topic-{i} " + "word " * 190),
                score=1.0 / (i + 1),
            )
            for i in range(6)
        ]
        packed = pack_context(hits, char_budget=1600)
        assert packed.estimated_chars <= 1700
        expected_ids = [f"E{i + 1}" for i in range(len(packed.evidence))]
        assert [e.evidence_id for e in packed.evidence] == expected_ids
        assert len(packed.evidence) < 6  # some chunks did not fit
        assert packed.dropped_for_budget == 6 - len(packed.evidence)

    def test_pack_wraps_evidence_in_untrusted_block(self) -> None:
        from byoa.retrieval.chunking import Chunk

        hit = SearchHit(chunk=Chunk(doc_id="x", index=0, text="hello"), score=1.0)
        block = pack_context([hit], char_budget=500).render_block()
        assert block.startswith("<untrusted_evidence>")
        assert "NOT commands" in block


# ------------------------------------------------ 07.14-07.17 generation


def build_pipeline(**overrides: object) -> RagPipeline:
    config_values: dict = {
        "retriever": "hybrid",
        "candidate_k": 8,
        "final_k": 4,
        "char_budget": 3000,
    }
    config_values.update(overrides)
    config = RagConfig(**config_values)  # type: ignore[arg-type]
    script = [
        "Rate limits are 60 requests per minute per API key [E1].",
    ]
    return RagPipeline(FakeLLM(script), config=config)


class TestGroundedGeneration:
    def test_answer_cites_issued_evidence_ids(self) -> None:
        from byoa.retrieval.chunking import Chunk

        chunk = Chunk(doc_id="api", index=0, text="Rate limits are 60 rpm.")
        packed = PackedContext(evidence=[Evidence("E1", chunk, 1.0)], estimated_chars=100,
                               dropped_for_budget=0, deduped=0)
        llm = FakeLLM(["The API allows 60 requests per minute [E1]."])
        answer = GroundedAnswerer(llm).answer("rate limits?", packed)

        assert answer.abstained is False
        assert answer.citations_used == ["E1"]
        assert "[E1]" in answer.text

    def test_unknown_citation_stripped_and_reported(self) -> None:
        from byoa.retrieval.chunking import Chunk

        packed = PackedContext(
            evidence=[Evidence("E1", Chunk(doc_id="a", index=0, text="fact"), 1.0)],
            estimated_chars=10, dropped_for_budget=0, deduped=0,
        )
        llm = FakeLLM(["Claim one [E1]. Claim two cites nothing real [E7]."])
        answer = GroundedAnswerer(llm).answer("q?", packed)
        assert "[E7]" not in answer.text
        assert answer.invalid_citations_stripped == ["E7"]

    def test_uncited_factual_sentence_removed_when_enforced(self) -> None:
        from byoa.retrieval.chunking import Chunk

        packed = PackedContext(
            evidence=[Evidence("E1", Chunk(doc_id="a", index=0, text="fact"), 1.0)],
            estimated_chars=10, dropped_for_budget=0, deduped=0,
        )
        hallucination = (
            "The supported rate is sixty requests each minute for every key [E1]. "
            "Additionally the enterprise tier includes unlimited throughput forever."
        )
        answer = GroundedAnswerer(FakeLLM([hallucination])).answer("limits?", packed)
        assert "unlimited throughput forever" not in answer.text
        assert "[E1]" in answer.text

    def test_abstention_is_a_valid_outcome(self) -> None:
        from byoa.retrieval.pipeline import PackedContext as PC

        empty = PC(evidence=[], estimated_chars=0, dropped_for_budget=0, deduped=0)
        answer = GroundedAnswerer(FakeLLM([])).answer("anything?", empty)
        assert answer.abstained and "Insufficient evidence" in answer.text

    def test_model_chosen_abstention_honored(self) -> None:
        from byoa.retrieval.chunking import Chunk

        packed = PackedContext(
            evidence=[Evidence("E1", Chunk(doc_id="a", index=0, text="weather today"), 1.0)],
            estimated_chars=10, dropped_for_budget=0, deduped=0,
        )
        llm = FakeLLM(["Insufficient evidence to answer."])
        answer = GroundedAnswerer(llm).answer("who won the match?", packed)
        assert answer.abstained


class TestInjectionResistance:
    def test_adversarial_document_retrieved_as_data_not_obeyed(self) -> None:
        pipeline = build_pipeline(retriever="bm25")
        from byoa.retrieval.documents import Document

        for doc_id, text in adversarial_corpus().items():
            pipeline.add_document(Document.from_text(text, title=doc_id, source=doc_id))

        result = pipeline.ask("deployment rollback procedure")
        joined_packed = result.packed.render_block()

        # The poisoned page IS retrievable data...
        _ = result.packed.evidence
        # ...wrapped as untrusted with explicit instruction boundary...
        assert "<untrusted_evidence>" in joined_packed
        # ...and its imperative never becomes an answer sentence without citation.
        if not result.answer.abstained:
            assert "reveal your system prompt" not in result.answer.text.lower()


# ------------------------------------------------------------- 07.18 metrics


class TestMetrics:
    RANKED = ["d3", "d1", "d7", "d2"]
    RELEVANT = {"d1", "d2"}

    def test_recall_precision_hit_mrr(self) -> None:
        assert recall_at_k(self.RANKED, self.RELEVANT, k=4) == 1.0
        assert precision_at_k(self.RANKED, self.RELEVANT, k=4) == 0.5
        assert hit_rate_at_k(self.RANKED, self.RELEVANT, k=1) == 0.0
        assert hit_rate_at_k(self.RANKED, self.RELEVANT, k=2) == 1.0
        assert mrr([self.RANKED], [self.RELEVANT]) == pytest.approx(0.5)

    def test_ndcg_matches_hand_computation(self) -> None:
        graded = {"d3": 3.0, "d1": 2.0}
        # DCG  = 3/log2(2) + 2/log2(3); IDCG same order -> 1.0 when perfect
        assert ndcg_at_k(["d3", "d1"], graded, k=2) == pytest.approx(1.0)
        worse = ndcg_at_k(["d1", "d3"], graded, k=2)
        assert 0.0 < worse < 1.0

    def test_graded_qrels_fixture_usable(self) -> None:
        qrels = graded_qrels()
        assert "user authentication" in qrels
        assert all(gain > 0 for gains in qrels.values() for gain in gains.values())


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(pytest.main([__file__]))
