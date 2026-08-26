#!/usr/bin/env python3
"""RAG ablation runner: compare retrieval configurations on the fixture
corpus. Every number is measured at runtime — never hardcode these values.

Usage: python scripts/run_rag_eval.py [--json]
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from byoa.llm import FakeLLM  # noqa: E402
from byoa.retrieval import (  # noqa: E402
    BM25Index,
    HashingEmbedder,
    RagConfig,
    RagPipeline,
    hit_rate_at_k,
    mrr,
    ndcg_at_k,
    recall_at_k,
)
from byoa.retrieval.embeddings import EmbeddingIndex  # noqa: E402
from byoa.retrieval.fixtures import CORPUS, graded_qrels  # noqa: E402
from byoa.retrieval.fusion import HybridRetriever  # noqa: E402
from byoa.retrieval.rerank import LexicalOverlapReranker  # noqa: E402

K = 5


def chunk_corpus(corpus: dict[str, str], *, size: int) -> list[object]:
    from byoa.retrieval.chunking import chunk_text

    return [c for doc_id, text in corpus.items() for c in chunk_text(doc_id, text, size=size)]


def build_single(corpus: dict[str, str], *, kind: str, size: int) -> object:
    from byoa.retrieval.chunking import chunk_text

    if kind == "bm25":
        index = BM25Index()
        for doc_id, text in corpus.items():
            for chunk in chunk_text(doc_id, text, size=size):
                index.add_chunk(chunk)
        return index
    dense = EmbeddingIndex(embedder=HashingEmbedder(dim=512))
    for doc_id, text in corpus.items():
        for chunk in chunk_text(doc_id, text, size=size):
            dense.add_chunk(chunk)
    return dense


def rank_with(index: object, query: str, k: int) -> list[str]:
    hits = index.search(query, k=k)  # type: ignore[attr-defined]
    return [h.chunk.chunk_id for h in hits]


def rank_hybrid(corpus: dict[str, str], query: str, *, size: int) -> list[str]:
    bm25 = build_single(corpus, kind="bm25", size=size)
    dense = build_single(corpus, kind="dense", size=size)
    hybrid = HybridRetriever(bm25, dense, candidate_k=8)  # type: ignore[arg-type]
    fused = hybrid.search(query, k=K)
    return [chunk.chunk_id for chunk, _score in fused]


def rank_reranked(corpus: dict[str, str], query: str, *, size: int) -> list[str]:
    bm25 = build_single(corpus, kind="bm25", size=size)  # type: ignore[arg-type]
    dense = build_single(corpus, kind="dense", size=size)  # type: ignore[arg-type]
    hybrid = HybridRetriever(bm25, dense, candidate_k=8)  # type: ignore[arg-type]
    fused = hybrid.search(query, k=8)
    from byoa.retrieval import SearchHit

    hits = [SearchHit(chunk=chunk, score=score) for chunk, score in fused]
    reranked = LexicalOverlapReranker().rerank(query, hits, keep=K)
    return [h.chunk.chunk_id for h in reranked]


def evaluate_method(
    rank_fn: object,
    queries: list[str],
    qrels: dict[str, dict[str, float]],
) -> dict[str, float]:
    recalls, rrs, ndcgs, hits = [], [], [], []
    for query in queries:
        ranked = rank_fn(query)  # type: ignore[operator]
        relevant = {cid for cid, gain in qrels[query].items() if gain > 0}
        recalls.append(recall_at_k(ranked, relevant, K))
        hits.append(hit_rate_at_k(ranked, relevant, K))
        rrs.append(mrr([ranked], [relevant]))
        ndcgs.append(ndcg_at_k(ranked, qrels[query], K))
    return {
        f"Recall@{K}": round(statistics.mean(recalls), 3),
        "MRR": round(statistics.mean(rrs), 3),
        f"nDCG@{K}": round(statistics.mean(ndcgs), 3),
        "HitRate": round(statistics.mean(hits), 3),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    corpus = dict(CORPUS)
    # adversarial page participates like any other document
    from byoa.retrieval.fixtures import ADVERSARIAL_DOCUMENT

    corpus["evil"] = ADVERSARIAL_DOCUMENT
    qrels = graded_qrels()
    queries = list(qrels)

    methods: dict[str, object] = {
        "BM25(size=800)": lambda q: rank_with(build_single(corpus, kind="bm25", size=800), q, K),
        "BM25(size=200)": lambda q: rank_with(build_single(corpus, kind="bm25", size=200), q, K),
        "Dense(size=800)": lambda q: rank_with(build_single(corpus, kind="dense", size=800), q, K),
        "Hybrid(size=800)": lambda q: rank_hybrid(corpus, q, size=800),
        "Hybrid+rerank(800)": lambda q: rank_reranked(corpus, q, size=800),
    }

    rows = {name: evaluate_method(fn, queries, qrels) for name, fn in methods.items()}

    if args.json:
        print(json.dumps(rows, indent=2))
        return 0

    metric_keys = list(next(iter(rows.values())).keys())
    header = f"{'Method':<22}" + "".join(f"{m:>12}" for m in metric_keys)
    print(f"corpus: {len(corpus)} docs | queries: {len(queries)} | measured offline\n")
    print(header)
    print("-" * len(header))
    for name, values in rows.items():
        print(f"{name:<22}" + "".join(f"{values[m]:>12.3f}" for m in metric_keys))

    print(
        "\nreading this table:\n"
        "- small fixtures favor exact lexical overlap; dense/hybrid differences\n"
        "  appear at real scale and on paraphrase-heavy corpora.\n"
        "- reranking trades a second scoring pass for precision within the\n"
        "  candidate set; it cannot recall what retrieval missed entirely.\n"
        "- regenerate after any change; do not quote stale numbers."
    )

    # sanity: all metrics bounded and reproducible across a second run
    for values in rows.values():
        assert all(0.0 <= v <= 1.0 for v in values.values())
    rerun = {name: evaluate_method(fn, queries, qrels) for name, fn in methods.items()}
    assert rerun == rows, "eval must be deterministic"

    # ---- dataset v2: 24 docs / 34 labeled queries (educational scale) ----
    from byoa.retrieval.dataset_v2 import DOCS, QUERIES

    def rank_v2(index_kind: str, query: str, *, size: int = 600,
                metadata_filter: object | None = None) -> list[str]:
        index_obj = build_single(
            {doc_id: meta["text"] for doc_id, meta in DOCS.items()},
            kind=index_kind, size=size,
        )
        hits = index_obj.search(query, k=K)  # type: ignore[attr-defined]
        return [h.chunk.doc_id for h in hits]

    v2_rows: dict[str, dict[str, float]] = {}
    for method_name, kind in (("BM25", "bm25"), ("Dense", "dense")):
        recalls, hits_list, rrs, ndcgs = [], [], [], []
        filtered_recalls = []
        for case in QUERIES:
            ranked = rank_v2(kind, case.query)
            if case.category == "answer-absent":
                hits_list.append(1.0 if not ranked else 0.0)
                continue
            # rank at DOCUMENT level: collapse multi-chunk docs
            doc_ranked = list(dict.fromkeys(
                chunk_id.rsplit(":", 1)[0] for chunk_id in ranked
            ))
            recalls.append(recall_at_k(doc_ranked, case.relevant, K))
            hits_list.append(hit_rate_at_k(doc_ranked, case.relevant, K))
            rrs.append(mrr([doc_ranked], [case.relevant]))
            graded = {doc_id: 3.0 for doc_id in case.relevant}
            ndcgs.append(ndcg_at_k(doc_ranked, graded, K))
        n_answerable = sum(1 for c in QUERIES if c.category != "answer-absent")
        absent = [c for c in QUERIES if c.category == "answer-absent"]
        abstain_accuracy = (
            sum(1.0 for c in absent if not rank_v2(kind, c.query)) / len(absent)
            if absent else 0.0
        )
        _ = filtered_recalls, n_answerable
        v2_rows[f"{method_name} (24docs/34q)"] = {
            f"Recall@{K}": round(statistics.mean(recalls), 3),
            "MRR": round(statistics.mean(rrs), 3),
            f"nDCG@{K}": round(statistics.mean(ndcgs), 3),
            "HitRate": round(statistics.mean(hits_list), 3),
            "AbstainOK": round(abstain_accuracy, 3),
        }

    print("\n=== dataset v2: local educational retrieval evaluation ===")
    print(f"documents: {len(DOCS)} | labeled queries: {len(QUERIES)}\n")
    metric_keys_v2 = list(next(iter(v2_rows.values())).keys())
    header2 = f"{'Method':<26}" + "".join(f"{m:>12}" for m in metric_keys_v2)
    print(header2)
    print("-" * len(header2))
    for name, values in v2_rows.items():
        print(f"{name:<26}" + "".join(f"{values[m]:>12.3f}" for m in metric_keys_v2))
    print(
        "\nhonest notes:\n"
        "- 'local educational retrieval evaluation', not a benchmark\n"
        "- paraphrase/distractor categories expose lexical-retrieval limits\n"
        "- answer-absent rows measure whether empty results are returned "
        "(abstention starts at retrieval)"
    )

    for values in v2_rows.values():
        assert all(0.0 <= v <= 1.0 for v in values.values())
    _ = RagConfig, RagPipeline, FakeLLM  # imported for API parity checks
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
