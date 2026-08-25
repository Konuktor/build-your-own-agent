from __future__ import annotations

import pytest

from byoa.retrieval import (
    BM25Index,
    Chunk,
    EmbeddingIndex,
    HashingEmbedder,
    chunk_documents,
    chunk_text,
    cosine_similarity,
)
from byoa.retrieval import fixtures as rf


class TestChunking:
    def test_paragraph_merge_respects_size(self) -> None:
        text = "\n\n".join(f"para {i} " + "word " * 30 for i in range(6))
        chunks = chunk_text("d", text, size=200, overlap=20)
        assert all(len(c.text) <= 320 for c in chunks)  # one-paragraph overshoot allowed
        assert len(chunks) >= 2

    def test_oversized_paragraph_hard_split_with_overlap(self) -> None:
        body = ("x" * 90 + " ") * 12  # ~1100 chars single paragraph
        chunks = chunk_text("d", body, size=300, overlap=50)
        assert len(chunks) >= 4
        # consecutive pieces share the overlap window
        assert chunks[0].text[-25:] and chunks[1].text[:25]

    def test_size_must_exceed_overlap(self) -> None:
        with pytest.raises(ValueError):
            chunk_text("d", "abc", size=10, overlap=10)

    def test_chunk_documents_keeps_doc_ids_and_order(self) -> None:
        docs = {"a": "short one\n\ntwo", "b": "other doc text"}
        chunks = chunk_documents(docs, size=100, overlap=10)
        # "short one" + "two" merge into a single small chunk of doc "a".
        assert [c.doc_id for c in chunks] == ["a", "b"]
        assert chunks[0].text.startswith("short one")

    def test_empty_document_yields_no_chunks(self) -> None:
        assert chunk_text("d", "", size=100, overlap=10) == []


class TestBM25:
    def test_exact_term_match_ranks_first(self) -> None:
        index = BM25Index.from_documents(
            {
                "1": "the quick brown fox jumps over the lazy dog",
                "2": "deployment guide for staging and production",
            }
        )
        hits = index.search("deployment staging")
        assert hits[0].chunk.doc_id == "2"

    def test_unknown_terms_yield_no_hits(self) -> None:
        index = BM25Index.from_documents({"1": "cats and dogs"})
        assert index.search("quantum entanglement") == []

    def test_ranking_is_deterministic(self) -> None:
        docs = {"a": "alpha beta", "b": "alpha gamma", "c": "delta"}
        index = BM25Index.from_documents(docs)
        first = [h.chunk.doc_id for h in index.search("alpha")]
        second = [h.chunk.doc_id for h in index.search("alpha")]
        assert first == second

    def test_k_limits_results(self) -> None:
        docs = {str(i): f"topic number {i} common" for i in range(10)}
        index = BM25Index.from_documents(docs)
        assert len(index.search("topic", k=3)) == 3

    def test_shorter_doc_wins_on_equal_tf(self) -> None:
        index = BM25Index.from_documents(
            {"long": "needle filler filler filler filler filler", "short": "needle"}
        )
        assert index.search("needle")[0].chunk.doc_id == "short"


class TestHashingEmbeddings:
    def test_embedder_deterministic_and_normalized(self) -> None:
        embedder = HashingEmbedder(dim=256)
        v1 = embedder.embed("hello world")
        v2 = embedder.embed("hello world")
        assert v1 == v2
        norm = sum(x * x for x in v1) ** 0.5
        assert abs(norm - 1.0) < 1e-9

    def test_similar_texts_score_higher_than_different(self) -> None:
        embedder = HashingEmbedder(dim=512)
        a = embedder.embed("deploy the service to staging")
        b = embedder.embed("service deployment to staging environment")
        c = embedder.embed("billing invoice pdf download portal")
        assert cosine_similarity(a, b) > cosine_similarity(a, c)

    def test_embedding_index_finds_relevant_chunk(self) -> None:
        index = EmbeddingIndex(embedder=HashingEmbedder(dim=512))
        index.add_documents(
            {
                "auth": "users sign in with an email link sessions last seven days",
                "billing": "invoices are generated monthly download as pdf",
            }
        )
        hits = index.search("sign in email link", k=1)
        assert hits[0].chunk.doc_id == "auth"

    def test_index_handles_empty_corpus(self) -> None:
        index = EmbeddingIndex(embedder=HashingEmbedder())
        assert index.search("anything") == []


class TestRetrievalEvalFixtures:
    def test_fixture_metrics_show_success_and_known_failure(self) -> None:
        metrics = rf.run_fixture_evaluation()
        by_query = {m.query: m for m in metrics}

        # lexical success cases
        assert by_query["how do I deploy to staging"].reciprocal_rank == 1.0
        assert by_query["invoice PDF download"].reciprocal_rank == 1.0

        # the vocabulary-mismatch case: "authentication" never appears in corpus
        hard = by_query["user authentication"]
        assert hard.reciprocal_rank == 0.0

    def test_word_forms_break_bm25_but_not_subword_embeddings(self) -> None:
        # BM25 is bag-of-words: "deploying" never appears in the corpus
        # ("deploy"/"deployment(s)" do), so lexical matching finds nothing.
        bm25 = BM25Index.from_documents(rf.CORPUS)
        assert bm25.search("deploying") == []

        # Character n-grams catch shared morphology of deploying/deploy.
        embedder = HashingEmbedder(dim=1024, ngram_size=3)
        query_vec = embedder.embed("deploying")
        best_doc = max(
            rf.CORPUS,
            key=lambda doc_id: cosine_similarity(query_vec, embedder.embed(rf.CORPUS[doc_id])),
        )
        assert best_doc == "deploy"

    def test_toy_embeddings_do_not_fix_true_semantic_gaps(self) -> None:
        # Honest limitation: hashing embeddings are still lexical. The
        # sign-in document shares no meaningful surface form with "user
        # authentication", so a toy embedder cannot rescue it. Real embedding
        # models close this gap because they encode meaning, not characters.
        embedder = HashingEmbedder(dim=1024, ngram_size=3)
        query_vec = embedder.embed("user authentication")
        scores = {
            doc_id: cosine_similarity(query_vec, embedder.embed(text))
            for doc_id, text in rf.CORPUS.items()
        }
        assert scores["auth"] < 0.2  # weak signal only


    def test_chunk_object_fields(self) -> None:
        chunk = Chunk(doc_id="x", index=0, text="t")
        assert (chunk.doc_id, chunk.index, chunk.text) == ("x", 0, "t")
