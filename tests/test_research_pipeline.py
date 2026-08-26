from __future__ import annotations

import json

from byoa.llm import FakeLLM
from byoa.research import (
    DeepResearchAgent,
    FixtureFetcher,
    FixtureSearchProvider,
    ResearchReport,
    find_citations,
)
from byoa.research.models import validate_provenance


def build_agent(script: list[object]) -> tuple[DeepResearchAgent, FakeLLM]:
    llm = FakeLLM(script)  # type: ignore[arg-type]
    agent = DeepResearchAgent(llm, FixtureSearchProvider(), FixtureFetcher())
    return agent, llm


QUERIES = '["rate limit quota", "latency improvements"]'


class TestHappyPath:
    script = [
        QUERIES,  # plan_queries
        json.dumps(
            [
                {
                    "passage": "P1",
                    "quote": (
                        "The Acme API allows 60 requests per minute per key on the free tier."
                    ),
                },
                {
                    "passage": "P1",
                    "quote": (
                        "When a client exceeds its quota, the API responds with HTTP 429 "
                        "and a Retry-After header."
                    ),
                },
            ]
        ),  # extract_evidence (both quotes verbatim in fixture text)
        json.dumps(
            [
                {
                    "statement": "The free tier allows 60 requests per minute per key.",
                    "evidence_ids": ["E1"],
                },
                {
                    "statement": "Exceeding quota yields HTTP 429 with Retry-After.",
                    "evidence_ids": ["E2"],
                },
            ]
        ),  # synthesize_claims
        "Free-tier clients get 60 requests per minute [S1]. "
        "Over-quota calls receive HTTP 429 [S1].",
    ]

    def test_report_is_grounded_and_validated(self) -> None:
        agent, _llm = build_agent(self.script)  # type: ignore[arg-type]
        report = agent.run("What are the Acme API rate limits?")

        assert report.sufficient
        assert len(report.claims) == 2
        assert len(report.evidence) == 2
        assert all(e.source_id == "S1" for e in report.evidence)
        # Rendered report: claim sentences + citations derived from evidence.
        assert "60 requests per minute" in report.markdown
        assert "- [S1]" in report.markdown or " [S1]" in report.markdown
        assert "## Sources" in report.markdown

        # The pipeline's own guarantees hold.
        from byoa.research import validate_citations

        validate_provenance(report)
        assert validate_citations(report) == []

    def test_trace_records_intermediate_steps(self) -> None:
        agent, _llm = build_agent(self.script)  # type: ignore[arg-type]
        report = agent.run("rate limits")
        trace = report.trace  # type: ignore[attr-defined]
        assert trace.queries == ["rate limit quota", "latency improvements"]
        assert trace.passages_before_dedupe >= trace.passages_after_dedupe > 0
        assert trace.fetched_urls and trace.fetched_urls[0].startswith("fixture://")


class TestFabricationResistance:
    script = [
        QUERIES,
        json.dumps(
            [
                {  # fabricated: this sentence does not exist in any source
                    "passage": "P1",
                    "quote": "Acme allows unlimited requests on every plan.",
                },
                {  # valid quote for contrast
                    "passage": "P1",
                    "quote": "Pro accounts receive 600 requests per minute.",
                },
                {"passage": "P99", "quote": "anything"},  # unknown passage label
            ]
        ),
        json.dumps(
            [{"statement": "Pro tier allows 600 rpm.", "evidence_ids": ["E1"]}]
        ),  # only E1 (the verbatim quote) survived validation
    ]

    def test_fabricated_quotes_are_dropped_not_reported(self) -> None:
        agent, _llm = build_agent(self.script)  # type: ignore[arg-type]
        report = agent.run("What are the rate limits?")

        trace = report.trace  # type: ignore[attr-defined]
        reasons = [d.reason for d in trace.dropped_quotes]
        assert "quote not verbatim in source" in reasons
        assert "unknown passage label" in reasons
        # Only the verifiable evidence made it into the report.
        expected = ["Pro accounts receive 600 requests per minute."]
        assert [e.quote for e in report.evidence] == expected

    def test_model_lies_never_reach_rendered_report(self) -> None:
        agent, _llm = build_agent(self.script)  # type: ignore[arg-type]
        report = agent.run("What are the rate limits?")

        # The fabricated "unlimited" sentence exists only in the scripted
        # model's head; the rendered report contains ONLY validated claims.
        assert "unlimited" not in report.markdown.lower()
        assert "600 rpm" in report.markdown or "600 requests per minute" in report.markdown

    def test_citations_in_markdown_always_resolve(self) -> None:
        agent, _llm = build_agent(self.script)  # type: ignore[arg-type]
        report = agent.run("rate limits")
        source_ids = {s.source_id for s in report.sources}
        body = report.markdown.split("\n## Sources\n", 1)[0]
        cited = find_citations(body)
        assert cited and cited <= source_ids


class TestInsufficientEvidence:
    def test_no_evidence_yields_explicit_insufficient_report(self) -> None:
        script = [
            QUERIES,
            "[]",  # extractor finds nothing relevant
        ]
        agent, _llm = build_agent(script)  # type: ignore[arg-type]
        report = agent.run("How many unicorns does Acme keep?")

        assert not report.sufficient
        assert "Insufficient evidence" in report.markdown
        assert report.claims == [] and report.evidence == []

    def test_all_quotes_rejected_counts_as_insufficient(self) -> None:
        script = [
            QUERIES,
            json.dumps([{"passage": "P1", "quote": "made up sentence that is nowhere"}]),
        ]
        agent, _llm = build_agent(script)  # type: ignore[arg-type]
        report: ResearchReport = agent.run("question")
        assert not report.sufficient
