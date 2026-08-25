"""Step 2 — Run the pipeline on deterministic fixtures.

Run: python chapters/08-deep-research/step_02_run_pipeline.py

SearchProvider and Fetcher are tiny protocols; here they are backed by an
in-memory corpus ranked with Chapter 07's BM25. Same interfaces a real web
implementation would expose.
"""

from __future__ import annotations

import json

from byoa.llm import FakeLLM
from byoa.research import DeepResearchAgent, FixtureFetcher, FixtureSearchProvider


def main() -> None:
    script = [
        '["rate limit quota", "pricing free tier"]',
        json.dumps(
            [
                {
                    "passage": "P1",
                    "quote": "The Acme API allows 60 requests per minute per key on the free tier.",
                }
            ]
        ),
        json.dumps(
            [{"statement": "Free tier allows 60 requests per minute.", "evidence_ids": ["E1"]}]
        ),
    ]
    agent = DeepResearchAgent(
        FakeLLM(script),  # type: ignore[arg-type]
        FixtureSearchProvider(),
        FixtureFetcher(),
    )
    report = agent.run("What are the Acme API rate limits?")

    trace = report.trace  # type: ignore[attr-defined]
    print("queries:", trace.queries)
    print("fetched:", trace.fetched_urls)
    print(f"passages: {trace.passages_before_dedupe} -> {trace.passages_after_dedupe} after dedupe")
    print("\nevidence:")
    for e in report.evidence:
        print(f"  {e.evidence_id} [{e.source_id}]: {e.quote[:60]}...")
    print("\nclaims:")
    for c in report.claims:
        print(f"  {c.claim_id}: {c.statement}")
    print("\nreport markdown:\n", report.markdown)


if __name__ == "__main__":
    main()
