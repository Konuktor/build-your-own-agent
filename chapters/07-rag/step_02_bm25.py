"""Step 2 — BM25: score every chunk against the query.

Run: python chapters/07-rag/step_02_bm25.py

Three intuitions encoded in the formula (see bm25.py docstring):
term saturation (k1), document-length normalization (b), rarity bonus (idf).
"""

from __future__ import annotations

from byoa.retrieval import BM25Index

DOCS = {
    "deploy": (
        "# Deployment\n\n"
        "Deploy with scripts/deploy.sh staging. Production needs two approvals.\n"
        "Rollbacks use the same script."
    ),
    "auth": "# Sign-in\n\nUsers sign in with an email link. Sessions last seven days.",
    "billing": "# Billing FAQ\n\nInvoices arrive monthly; download PDFs in the billing portal.",
}


def main() -> None:
    index = BM25Index.from_documents(DOCS)

    for query in ("rollback production", "sign in session", "invoice pdf", "quantum unicorn"):
        print(f"query: {query!r}")
        hits = index.search(query, k=3)
        if not hits:
            print("  (no matches — honest empty result)")
            continue
        for hit in hits:
            print(f"  {hit.score:6.2f}  {hit.chunk.doc_id}:{hit.chunk.index}")
        print()


if __name__ == "__main__":
    main()
