"""Step 3 — Embeddings without a model: hashing char n-grams + cosine.

Run: python chapters/07-rag/step_03_embeddings.py

HashingEmbedder shows the *pipeline* of vector search (embed -> compare ->
rank) with zero dependencies. It catches word-form similarity; it does NOT
understand meaning — the last demo makes that limitation explicit.
"""

from __future__ import annotations

from byoa.retrieval import HashingEmbedder, cosine_similarity


def main() -> None:
    embedder = HashingEmbedder(dim=512)

    a = embedder.embed("deploying the service to staging")
    b = embedder.embed("deployment to staging environment")
    c = embedder.embed("billing invoices pdf download")

    print(f"deploying  vs deployment : {cosine_similarity(a, b):.3f}  (word forms: high)")
    print(f"deploying  vs billing    : {cosine_similarity(a, c):.3f}  (unrelated: low)")

    print("\nThe honest limit:")
    q = embedder.embed("user authentication")
    sign_in_doc = "Users sign in with an email link. Sessions last seven days."
    score = cosine_similarity(q, embedder.embed(sign_in_doc))
    print(f"'user authentication' vs sign-in doc: {score:.3f}")
    print("(weak! real embedding models understand these mean the same thing)")


if __name__ == "__main__":
    main()
