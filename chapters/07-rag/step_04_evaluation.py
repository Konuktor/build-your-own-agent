"""Step 4 — Evaluate retrieval like any other system: metrics on labels.

Run: python chapters/07-rag/step_04_evaluation.py
"""

from __future__ import annotations

from byoa.retrieval import BM25Index, evaluate, mean_reciprocal_rank
from byoa.retrieval.fixtures import CORPUS, relevance_cases


def main() -> None:
    index = BM25Index.from_documents(CORPUS)
    metrics = evaluate(index, relevance_cases(), k=3)

    for m in metrics:
        print(m.render())

    print(f"\nMRR over fixture set: {mean_reciprocal_rank(metrics):.2f}")
    print(
        "\nNote the 'user authentication' row: reciprocal rank 0.0 is the known "
        "vocabulary-mismatch failure. Good evaluation suites keep failure cases "
        "visible so you can prove when an upgrade actually helps."
    )


if __name__ == "__main__":
    main()
