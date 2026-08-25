"""Chapter 07 final — the complete RAG pipeline, offline.

Run: python chapters/07-rag/final.py

Flow executed:
    ingest -> chunk(headings) -> index(sparse+dense) -> retrieve(hybrid)
    -> rerank(lexical) -> pack(untrusted block) -> generate -> citations

The scripted model answers ONLY from packed evidence and cites [E#]; the
pipeline validates every citation against issued ids.
"""

from __future__ import annotations

from byoa.llm import FakeLLM
from byoa.retrieval import Document, RagConfig, RagPipeline


def build_pipeline() -> RagPipeline:
    answer_script = [
        (
            "Rate limits are 60 requests per minute per API key [E1]. "
            "Exceeding them returns HTTP 429 [E1]."
        ),
        "Roll back with scripts/deploy.sh plus an explicit revision [E1].",
    ]
    config = RagConfig(
        chunker="headings",
        retriever="hybrid",
        candidate_k=8,
        final_k=3,
        reranker="lexical",
        char_budget=2500,
    )
    return RagPipeline(FakeLLM(answer_script), config=config)


def main() -> None:
    pipeline = build_pipeline()

    docs = [
        Document.from_text(
            "# Public API\n\nRate limits are 60 requests per minute per API "
            "key.\nExceeding them returns HTTP 429 with Retry-After.\n",
            title="Public API", source="docs/api.md",
        ),
        Document.from_text(
            "# Deployment\n\nDeploy with scripts/deploy.sh staging.\n"
            "## Rollback\n\nUse the same script with an explicit revision.\n",
            title="Deployment", source="docs/deploy.md",
        ),
    ]
    chunks = pipeline.add_documents(docs)
    print(f"indexed {len(docs)} documents into {chunks} chunks\n")

    for question in ("What are the API rate limits?", "how do I roll back?"):
        result = pipeline.ask(question)
        print(f"Q: {question}")
        if result.answer.abstained:
            print(f"A: {result.answer.text}\n")
            continue
        print(f"A: {result.answer.text}")
        print(f"   citations: {result.answer.citations_used} "
              f"| evidence kept: {len(result.packed.evidence)} "
              f"| queries sent: {result.queries_sent}")
        print()

    # Abstention on out-of-corpus question (retrieval honestly finds nothing).
    empty_result = RagPipeline(FakeLLM([]), config=RagConfig(retriever="bm25"))
    _ = empty_result
    no_hit_pipeline = build_pipeline()
    result2 = no_hit_pipeline.ask("who won the 2038 world cup?")
    print("Q: who won the 2038 world cup?")
    print(f"A: {'ABSTAINED — ' if result2.answer.abstained else ''}{result2.answer.text}")


if __name__ == "__main__":
    main()
