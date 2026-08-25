"""Chapter 08 final — full research run, plus a fabrication attempt.

Run:
    python chapters/08-deep-research/final.py               # grounded report
    python chapters/08-deep-research/final.py --fabricate   # defenses fire
    python chapters/08-deep-research/final.py --unanswerable  # honest failure
"""

from __future__ import annotations

import argparse
import json

from byoa.llm import FakeLLM
from byoa.research import DeepResearchAgent, FixtureFetcher, FixtureSearchProvider

QUERIES = '["rate limits quota", "429 retry behavior"]'

GOOD_EVIDENCE = json.dumps(
    [
        {
            "passage": "P1",
            "quote": "The Acme API allows 60 requests per minute per key on the free tier.",
        },
        {
            "passage": "P1",
            "quote": (
                "When a client exceeds its quota, the API responds with HTTP 429 "
                "and a Retry-After header."
            ),
        },
    ]
)
GOOD_CLAIMS = json.dumps(
    [
        {"statement": "Free tier allows 60 requests per minute.", "evidence_ids": ["E1"]},
        {
            "statement": "Over-quota requests receive HTTP 429 with Retry-After.",
            "evidence_ids": ["E2"],
        },
    ]
)


def build(script: list[object]) -> DeepResearchAgent:
    return DeepResearchAgent(
        FakeLLM(script),  # type: ignore[arg-type]
        FixtureSearchProvider(),
        FixtureFetcher(),
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--fabricate", action="store_true")
    parser.add_argument("--unanswerable", action="store_true")
    args = parser.parse_args()

    if args.fabricate:
        script: list[object] = [
            QUERIES,
            # The model invents two quotes and one bogus passage label.
            json.dumps(
                [
                    {"passage": "P1", "quote": "Acme gives unlimited requests to everyone."},
                    {"passage": "P1", "quote": "Pro accounts receive 600 requests per minute."},
                    {"passage": "P42", "quote": "anything"},
                ]
            ),
            json.dumps(
                [
                    # A claim the evidence does NOT support: it will vanish,
                    # because reports are rendered from validated claims only.
                    {"statement": "Free tier is unlimited.", "evidence_ids": []},
                    {
                        "statement": "Pro accounts receive 600 requests per minute.",
                        "evidence_ids": ["E1"],
                    },
                ]
            ),
        ]
        agent = build(script)
        report = agent.run("What are the rate limits?")
    elif args.unanswerable:
        agent = build([QUERIES, "[]"])
        report = agent.run("How many unicorns live in Acme headquarters?")
    else:
        agent = build([QUERIES, GOOD_EVIDENCE, GOOD_CLAIMS])
        report = agent.run("What are the Acme API rate limits?")

    trace = report.trace  # type: ignore[attr-defined]
    print("=" * 64)
    print(f"QUESTION: {report.question}")
    print("=" * 64)
    print("queries :", trace.queries)
    print("sources :", [(s.source_id, s.url) for s in report.sources])
    if trace.dropped_quotes:
        print("\ndropped (fabrication defense):")
        for d in trace.dropped_quotes:
            print(f"  [{d.reason}] {d.quote[:60]}...")
    if trace.dropped_citations:
        print("stripped citations:", trace.dropped_citations)

    print("\nevidence:")
    for e in report.evidence:
        print(f"  {e.evidence_id} [{e.source_id}]: {e.quote[:70]}...")
    print("\nclaims:")
    for c in report.claims:
        print(f"  {c.claim_id}: {c.statement}")

    from byoa.research import validate_provenance

    validate_provenance(report)
    print("\nprovenance validated: every quote verbatim, every citation real")

    print("\nREPORT")
    print("-" * 64)
    # The rendered markdown already ends with the Sources section.
    print(report.markdown)


if __name__ == "__main__":
    main()
