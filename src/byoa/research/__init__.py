"""Grounded research pipeline: sources -> evidence -> claims -> report."""

from .models import (
    Claim,
    ClaimStatus,
    Evidence,
    ReportValidationError,
    ResearchReport,
    Source,
    find_citations,
    normalize_ws,
    quote_in_source,
    validate_citations,
    validate_provenance,
)
from .pipeline import DeepResearchAgent, Passage, dedupe_passages, jaccard_shingles
from .providers import (
    FIXTURE_DOCUMENTS,
    Fetcher,
    FixtureFetcher,
    FixtureSearchProvider,
    SearchProvider,
    SearchResult,
)

__all__ = [
    "FIXTURE_DOCUMENTS",
    "Claim",
    "ClaimStatus",
    "DeepResearchAgent",
    "Evidence",
    "Fetcher",
    "FixtureFetcher",
    "FixtureSearchProvider",
    "Passage",
    "ReportValidationError",
    "ResearchReport",
    "SearchProvider",
    "SearchResult",
    "Source",
    "dedupe_passages",
    "find_citations",
    "jaccard_shingles",
    "normalize_ws",
    "quote_in_source",
    "validate_citations",
    "validate_provenance",
]
