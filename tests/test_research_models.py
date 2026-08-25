from __future__ import annotations

import pytest

from byoa.research import (
    FIXTURE_DOCUMENTS,
    Claim,
    Evidence,
    FixtureFetcher,
    FixtureSearchProvider,
    ReportValidationError,
    ResearchReport,
    Source,
    dedupe_passages,
    find_citations,
    jaccard_shingles,
    quote_in_source,
    validate_citations,
    validate_provenance,
)
from byoa.research.pipeline import Passage


class TestQuoteChecking:
    def test_exact_and_whitespace_tolerant_match(self) -> None:
        text = "The API allows 60 requests per minute per key."
        assert quote_in_source("60 requests per minute", text)
        assert quote_in_source("60  requests\nper minute", text)
        assert not quote_in_source("600 requests per minute", text)

    def test_citation_scanner(self) -> None:
        found = find_citations("A [S1] and [S3] but not [s2] or S4.")
        assert found == {"S1", "S3"}


class TestDedupe:
    def test_near_duplicates_removed(self) -> None:
        source = Source(source_id="S1", title="t", url="u", text="x")
        p = lambda i, t: Passage(source=source, index=i, text=t)  # noqa: E731
        base = (
            "the api allows sixty requests per minute per key on free tier "
            "accounts and quotas reset every minute without notice"
        )
        passages = [
            p(0, base),
            p(1, base + " today"),  # near-duplicate (one extra word)
            p(2, "completely different content about billing invoices and pdf downloads"),
        ]
        kept = dedupe_passages(passages, threshold=0.7)
        assert len(kept) == 2
        assert kept[0].text != kept[1].text

    def test_jaccard_bounds(self) -> None:
        a = "one two three four five"
        assert jaccard_shingles(a, a) == 1.0
        assert jaccard_shingles(a, "totally other words here now") < 0.2


class TestProvenanceValidation:
    def make_report(self, **overrides: object) -> ResearchReport:
        source = Source(
            source_id="S1", title="Docs", url="fixture://a", text="Quota is 60 requests per minute."
        )
        report = ResearchReport(question="q")
        report.sources = [source]
        report.evidence = [
            Evidence(evidence_id="E1", source_id="S1", quote="60 requests per minute")
        ]
        claims = (Claim(claim_id="C1", statement="Free tier allows 60 rpm.", evidence_ids=("E1",)),)
        report.claims = list(claims)
        for key, value in overrides.items():
            setattr(report, key, value)
        return report

    def test_valid_report_passes(self) -> None:
        report = self.make_report()
        validate_provenance(report)
        assert validate_citations(report) == []

    def test_fabricated_quote_rejected(self) -> None:
        bad_evidence = Evidence(
            evidence_id="E1", source_id="S1", quote="quota is unlimited forever"
        )
        with pytest.raises(ReportValidationError, match="not found verbatim"):
            validate_provenance(self.make_report(evidence=[bad_evidence]))

    def test_unknown_source_reference_rejected(self) -> None:
        bad = Evidence(evidence_id="E1", source_id="S9", quote="60 requests")
        with pytest.raises(ReportValidationError, match="unknown source"):
            validate_provenance(self.make_report(evidence=[bad]))

    def test_claim_referencing_missing_evidence_rejected(self) -> None:
        bad_claims = (Claim(claim_id="C1", statement="x", evidence_ids=("E99",)),)
        with pytest.raises(ReportValidationError, match="unknown evidence"):
            validate_provenance(self.make_report(claims=bad_claims))

    def test_orphaned_evidence_rejected(self) -> None:
        extra = Evidence(evidence_id="E2", source_id="S1", quote="60 requests per minute")
        report = self.make_report()
        report.evidence.append(extra)
        with pytest.raises(ReportValidationError, match="unused evidence"):
            validate_provenance(report)


class TestFixtures:
    def test_fixture_search_ranks_relevant_document_first(self) -> None:
        provider = FixtureSearchProvider()
        results = provider.search("rate limit quota requests")
        assert results and "Rate Limits" in results[0].title

    def test_fixture_fetcher_roundtrip(self) -> None:
        fetcher = FixtureFetcher()
        entry = fetcher.fetch(next(iter(FIXTURE_DOCUMENTS)))
        assert entry and len(entry[1]) > 50

    def test_fetcher_unknown_url_returns_none(self) -> None:
        assert FixtureFetcher().fetch("fixture://missing") is None
