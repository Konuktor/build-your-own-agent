"""Data model for grounded research: sources, evidence, claims, reports.

The separation is the whole point of Chapter 08:

- **Source**   : where information came from (fetchable document)
- **Evidence** : an *exact quote* from one source (programmatically verified)
- **Claim**    : a statement supported by specific evidence ids
- **Report**   : prose + citation map connecting claims back to sources

A sentence may not appear in the report unless it traces to evidence, and
evidence may not exist unless its quote occurs verbatim in a fetched source.
That is how the pipeline makes fabrication structurally hard.
"""

from __future__ import annotations

import hashlib
import re
import time
from dataclasses import dataclass, field
from enum import StrEnum


class ClaimStatus(StrEnum):
    SUPPORTED = "supported"
    PARTIALLY_SUPPORTED = "partially_supported"
    UNSUPPORTED = "unsupported"
    CONTRADICTED = "contradicted"


def content_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


@dataclass(frozen=True)
class Source:
    source_id: str  # "S1", "S2", ...
    title: str
    url: str
    text: str
    retrieved_at: float = field(default_factory=time.time)
    hash: str = ""


@dataclass(frozen=True)
class Evidence:
    """An exact supporting span plus the query that surfaced it."""

    evidence_id: str  # "E1", ...
    source_id: str
    quote: str
    query: str = ""


@dataclass(frozen=True)
class Claim:
    claim_id: str  # "C1", ...
    statement: str
    evidence_ids: tuple[str, ...]
    status: ClaimStatus = ClaimStatus.SUPPORTED
    conflicting_evidence: tuple[str, ...] = ()


@dataclass
class ResearchReport:
    question: str
    queries: list[str] = field(default_factory=list)
    markdown: str = ""
    sources: list[Source] = field(default_factory=list)
    evidence: list[Evidence] = field(default_factory=list)
    claims: list[Claim] = field(default_factory=list)
    sufficient: bool = False

    def sources_section(self) -> str:
        lines = ["## Sources"]
        for source in self.sources:
            lines.append(f"- [{source.source_id}] {source.title} — {source.url}")
        return "\n".join(lines)


def normalize_ws(text: str) -> str:
    """Collapse whitespace so quotes match despite formatting differences."""
    return re.sub(r"\s+", " ", text).strip()


def quote_in_source(quote: str, source_text: str) -> bool:
    """Exact-quote check tolerant to whitespace differences only."""
    return normalize_ws(quote) in normalize_ws(source_text)


class ReportValidationError(Exception):
    pass


def validate_provenance(report: ResearchReport) -> None:
    """Raise if any claim/evidence/citation link is broken."""
    source_ids = {s.source_id for s in report.sources}
    sources_by_id = {s.source_id: s for s in report.sources}
    evidence_ids = {e.evidence_id for e in report.evidence}

    for ev in report.evidence:
        if ev.source_id not in source_ids:
            raise ReportValidationError(
                f"{ev.evidence_id} references unknown source {ev.source_id}"
            )
        if not quote_in_source(ev.quote, sources_by_id[ev.source_id].text):
            raise ReportValidationError(
                f"{ev.evidence_id}: quote not found verbatim in {ev.source_id}"
            )

    cited_evidence: set[str] = set()
    for claim in report.claims:
        for eid in claim.evidence_ids:
            if eid not in evidence_ids:
                raise ReportValidationError(
                    f"{claim.claim_id} references unknown evidence {eid}"
                )
            cited_evidence.add(eid)

    # Every piece of evidence must be used by some claim (no orphan quotes).
    orphaned = evidence_ids - cited_evidence
    if orphaned:
        raise ReportValidationError(f"unused evidence: {sorted(orphaned)}")


def find_citations(markdown: str) -> set[str]:
    """All [Sn]-style source citations appearing in markdown text."""
    return set(re.findall(r"\[(S\d+)\]", markdown))


def validate_citations(report: ResearchReport) -> list[str]:
    """Return citations in the report *body* that do NOT resolve to a source.

    The generated Sources section is excluded: every line there legitimately
    starts with a [Sn] marker.
    """
    body = report.markdown.split("\n## Sources\n", 1)[0]
    source_ids = {s.source_id for s in report.sources}
    return sorted(find_citations(body) - source_ids)


__all__ = [
    "Claim",
    "Evidence",
    "ReportValidationError",
    "ResearchReport",
    "Source",
    "find_citations",
    "normalize_ws",
    "quote_in_source",
    "validate_citations",
    "validate_provenance",
]
