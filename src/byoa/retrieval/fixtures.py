"""A small deterministic fixture corpus with relevance labels.

Documents intentionally include a hard case: the "authentication" question is
answered by a document that never uses the word (it says "sign-in"), showing
lexical retrieval failing where embeddings or query expansion would help.
"""

from __future__ import annotations

from .bm25 import BM25Index
from .eval import (
    QueryMetrics,
    RelevanceCase,
    evaluate,
    make_index_from_chunks,
    mean_reciprocal_rank,
)

CORPUS: dict[str, str] = {
    "deploy": (
        "# Deployment Guide\n\n"
        "To deploy the service, run `scripts/deploy.sh staging` from the repository root.\n"
        "Deployments to production require two approvals and pass the release checklist.\n\n"
        "Rollbacks use the same script: `scripts/deploy.sh rollback production`.\n"
    ),
    "auth": (
        "# Sign-in Architecture\n\n"
        "Users sign in with an email link. Sessions last seven days.\n"
        "The sign-in page redirects to the dashboard after success.\n\n"
        "Rate limiting allows ten attempts per hour per address.\n"
    ),
    "billing": (
        "# Billing FAQ\n\n"
        "Invoices are generated on the first day of each month.\n"
        "Customers can download invoices as PDFs from the billing portal.\n"
    ),
}


def relevance_cases() -> list[RelevanceCase]:
    return [
        RelevanceCase(query="how do I deploy to staging", relevant={("deploy", 0)}),
        RelevanceCase(
            query="rollback procedure",
            relevant={("deploy", i) for i in range(2)},
        ),
        RelevanceCase(query="invoice PDF download", relevant={("billing", 0)}),
        # Vocabulary-mismatch failure case: no lexical overlap with "auth".
        RelevanceCase(query="user authentication", relevant=set()),
    ]


def run_fixture_evaluation() -> list[QueryMetrics]:
    index = BM25Index.from_documents(CORPUS)
    return evaluate(index, relevance_cases(), k=3)


__all__ = [
    "CORPUS",
    "QueryMetrics",
    "RelevanceCase",
    "BM25Index",
    "evaluate",
    "make_index_from_chunks",
    "mean_reciprocal_rank",
    "relevance_cases",
    "run_fixture_evaluation",
]
