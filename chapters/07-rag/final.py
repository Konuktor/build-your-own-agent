"""Chapter 07 final — a grounded answer: retrieve first, then answer.

Run: python chapters/07-rag/final.py

The model may only use the retrieved chunks. Each claim carries its source
tag [doc:chunk]. If nothing relevant is retrieved, the demo refuses to
answer — retrieval failure must be visible, not hallucinated over.
"""

from __future__ import annotations

from byoa.context import estimate_tokens
from byoa.llm import LLM, FakeLLM, Message
from byoa.retrieval import BM25Index

DOCS = {
    "handbook": (
        "# Engineering Handbook\n\n"
        "On-call rotation changes every Monday at 10:00.\n"
        "Sev1 incidents page the primary on-call immediately.\n\n"
        "Deploy freezes apply during company-wide events.\n"
    ),
    "api": (
        "# Public API\n\n"
        "Rate limits are 60 requests per minute per API key.\n"
        "Exceeding them returns HTTP 429 with Retry-After.\n"
    ),
}


def build_index() -> BM25Index:
    return BM25Index.from_documents(DOCS)


def rag_answer(llm: LLM, index: BM25Index, question: str, *, k: int = 2) -> str:
    hits = index.search(question, k=k)
    if not hits:
        return "(no relevant documents found — refusing to guess)"

    context_blocks = [f"[{h.chunk.doc_id}:{h.chunk.index}]\n{h.chunk.text}" for h in hits]
    context = "\n\n".join(context_blocks)

    prompt = (
        "Answer using ONLY the numbered context blocks. Cite blocks as "
        "[doc:index] after each sentence. Context:\n\n" + context + f"\n\nQuestion: {question}"
    )
    print(f"(prompt: ~{estimate_tokens(prompt)} estimated tokens for {len(hits)} chunks)")
    response = llm.complete([Message(role="user", content=prompt)])
    return response.message.text()


def main() -> None:
    index = build_index()

    print("Q: What are the API rate limits?")
    answerer = FakeLLM(
        [
            "Rate limits are 60 requests per minute per API key [api:0]. "
            "Exceeding them returns HTTP 429 with Retry-After [api:0]."
        ]
    )
    print("A:", rag_answer(answerer, index, "API rate limit requests per minute"))

    print("\nQ: How do I file my quarterly taxes? (deliberately not in the corpus)")
    refuser = FakeLLM([])  # must never be reached when retrieval fails honestly
    print("A:", rag_answer(refuser, index, "quarterly tax filing deadlines"))


if __name__ == "__main__":
    main()
