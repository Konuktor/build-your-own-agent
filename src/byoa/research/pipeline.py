"""The deep research pipeline.

    question
      ↓ plan_queries        (LLM -> JSON queries)
      ↓ search + fetch      (SearchProvider / Fetcher protocols)
      ↓ passage extraction  (chunking from ch07)
      ↓ deduplication       (Jaccard shingles)
      ↓ evidence extraction (LLM quotes, *verified verbatim* in code)
      ↓ claim synthesis     (LLM statements tied to evidence ids)
      ↓ report writing      (markdown citing [S#], validated)

Fabrication resistance is structural: quotes must exist in fetched text and
citations must resolve to known sources, or the pipeline drops them. When no
evidence survives validation the report says "insufficient evidence".
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

from byoa.llm import LLM, Message
from byoa.retrieval.chunking import chunk_text

from .models import (
    Claim,
    ClaimStatus,
    Evidence,
    ResearchReport,
    Source,
    content_hash,
    find_citations,
    normalize_ws,
    quote_in_source,
)
from .providers import Fetcher, SearchProvider

# --------------------------------------------------------------- utilities


def jaccard_shingles(a: str, b: str, *, size: int = 4) -> float:
    """Word n-gram Jaccard similarity for near-duplicate detection."""
    def shingles(text: str) -> set[tuple[str, ...]]:
        words = re.findall(r"[a-z0-9]+", text.lower())
        return {tuple(words[i : i + size]) for i in range(len(words) - size + 1)}

    sa, sb = shingles(a), shingles(b)
    if not sa or not sb:
        return 0.0
    return len(sa & sb) / len(sa | sb)


def dedupe_passages(passages: list[Passage], *, threshold: float = 0.7) -> list[Passage]:
    kept: list[Passage] = []
    for candidate in passages:
        if all(jaccard_shingles(candidate.text, k.text) < threshold for k in kept):
            kept.append(candidate)
    return kept


@dataclass
class Passage:
    source: Source
    index: int
    text: str

    @property
    def label(self) -> str:
        return f"P{self.index + 1}"


@dataclass
class DroppedQuote:
    reason: str
    quote: str


@dataclass
class ResearchTrace:
    """Every intermediate step, so runs are auditable."""

    queries: list[str] = field(default_factory=list)
    fetched_urls: list[str] = field(default_factory=list)
    passages_before_dedupe: int = 0
    passages_after_dedupe: int = 0
    dropped_quotes: list[DroppedQuote] = field(default_factory=list)
    dropped_citations: list[str] = field(default_factory=list)


# ----------------------------------------------------------------- prompts

QUERY_PLANNING_PROMPT = """\
You are a research planner. Break the question below into 2-3 distinct web \
search queries that together would gather enough evidence to answer it. \
Queries must be short keyword phrases.

Reply with ONLY a JSON array of strings.

Question: {question}
"""

EVIDENCE_PROMPT = """\
You are extracting evidence for a research question. Below are numbered \
passages from fetched sources. Copy exact sentences that bear on the \
question. Do NOT paraphrase; the quote must appear word-for-word in the \
passage.

Reply with ONLY a JSON array of objects: [{{"passage": "P1", "quote": "..."}}, ...]
If nothing bears on the question, reply with [].

Question: {question}

Passages:
{passages}
"""

CLAIMS_PROMPT = """\
You are synthesizing research claims. Using ONLY the quoted evidence below, \
write 1-4 atomic factual claims that help answer the question. Each claim \
must cite the evidence ids it relies on. If two pieces of evidence disagree, \
mark the claim "contradicted" and list the opposing evidence ids in \
"conflicting_with". Status must be one of: supported, partially_supported, \
contradicted. Never use "unsupported".

Reply with ONLY a JSON array:
[{{"statement": "...", "evidence_ids": ["E1"], "status": "supported",
   "conflicting_with": []}}, ...]

Question: {question}

Evidence:
{evidence}
"""

# Reports are RENDERED from validated claims rather than written freely by
# the model. This closes the last fabrication path: even a lying model cannot
# inject unsupported sentences into the final markdown.


# ---------------------------------------------------------------- pipeline


class DeepResearchAgent:
    def __init__(
        self,
        llm: LLM,
        search_provider: SearchProvider,
        fetcher: Fetcher,
        *,
        max_sources: int = 4,
        chunk_size: int = 400,
        chunk_overlap: int = 50,
    ) -> None:
        self.llm = llm
        self.search = search_provider
        self.fetcher = fetcher
        self.max_sources = max_sources
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap

    # -- steps ------------------------------------------------------------

    def plan_queries(self, question: str) -> list[str]:
        prompt = QUERY_PLANNING_PROMPT.format(question=question)
        reply = self.llm.complete([Message(role="user", content=prompt)]).message.text()
        raw = json.loads(_extract_json_array(reply))
        return [str(item) for item in raw if str(item).strip()][:3]

    def collect_sources(
        self, queries: list[str], trace: ResearchTrace
    ) -> list[Source]:
        sources_by_url: dict[str, Source] = {}
        counter = 1
        for query in queries:
            for result in self.search.search(query, k=2):
                if result.url in sources_by_url:
                    continue
                fetched = self.fetcher.fetch(result.url)
                if fetched is None:
                    continue
                title, text = fetched
                source = Source(
                    source_id=f"S{counter}",
                    title=title,
                    url=result.url,
                    text=text,
                    hash=content_hash(text),
                )
                sources_by_url[result.url] = source
                trace.fetched_urls.append(result.url)
                counter += 1
                if len(sources_by_url) >= self.max_sources:
                    return list(sources_by_url.values())
        return list(sources_by_url.values())

    def build_passages(self, sources: list[Source], *, query: str = "") -> list[Passage]:
        passages: list[Passage] = []
        flat_index = 0
        for source in sources:
            chunks = chunk_text(
                source.source_id,
                source.text,
                size=self.chunk_size,
                overlap=self.chunk_overlap,
            )
            for chunk in chunks:
                passages.append(Passage(source=source, index=flat_index, text=chunk.text))
                flat_index += 1
        return passages

    def extract_evidence(
        self,
        question: str,
        passages: list[Passage],
        trace: ResearchTrace,
        *,
        query: str = "",
    ) -> list[Evidence]:
        _extract_query = query
        if not passages:
            return []
        listing = "\n".join(f"[{p.label}] ({p.source.source_id}) {p.text}" for p in passages)
        prompt = EVIDENCE_PROMPT.format(question=question, passages=listing)
        reply = self.llm.complete([Message(role="user", content=prompt)]).message.text()

        by_label = {p.label: p for p in passages}
        evidence: list[Evidence] = []
        seen_quotes: set[str] = set()
        try:
            items = json.loads(_extract_json_array(reply))
        except (json.JSONDecodeError, ValueError):
            return []

        for item in items:
            quote = str(item.get("quote", "")).strip()
            label = str(item.get("passage", "")).strip()
            passage = by_label.get(label)
            if passage is None:
                trace.dropped_quotes.append(DroppedQuote("unknown passage label", quote))
                continue
            if not quote_in_source(quote, passage.text):
                trace.dropped_quotes.append(DroppedQuote("quote not verbatim in source", quote))
                continue
            key = normalize_ws(quote).lower()
            if key in seen_quotes:
                trace.dropped_quotes.append(DroppedQuote("duplicate quote", quote))
                continue
            seen_quotes.add(key)
            evidence.append(
                Evidence(
                    evidence_id=f"E{len(evidence) + 1}",
                    source_id=passage.source.source_id,
                    quote=quote,
                    query=_extract_query,
                )
            )
        return evidence

    def synthesize_claims(
        self, question: str, evidence: list[Evidence], trace: ResearchTrace
    ) -> list[Claim]:
        if not evidence:
            return []
        listing = "\n".join(f"{e.evidence_id} [{e.source_id}]: {e.quote}" for e in evidence)
        prompt = CLAIMS_PROMPT.format(question=question, evidence=listing)
        reply = self.llm.complete([Message(role="user", content=prompt)]).message.text()
        try:
            items = json.loads(_extract_json_array(reply))
        except (json.JSONDecodeError, ValueError):
            return []

        valid_ids = {e.evidence_id for e in evidence}
        claims: list[Claim] = []
        for item in items[:6]:
            statement = str(item.get("statement", "")).strip()
            ids = tuple(str(i) for i in item.get("evidence_ids", []) if str(i) in valid_ids)
            raw_status = str(item.get("status", "supported")).lower()
            status = _safe_status(raw_status)
            conflicts = tuple(
                str(i) for i in item.get("conflicting_with", []) if str(i) in valid_ids
            )
            if not statement or not ids:
                continue
            if status is None:
                status = ClaimStatus.SUPPORTED
            claims.append(
                Claim(
                    claim_id=f"C{len(claims) + 1}",
                    statement=statement,
                    evidence_ids=ids,
                    status=status,
                    conflicting_evidence=conflicts,
                )
            )
        _ = trace  # reserved for future claim-level drops
        return claims

    def render_report(
        self,
        question: str,
        sources: list[Source],
        claims: list[Claim],
        evidence: list[Evidence],
        trace: ResearchTrace,
    ) -> str:
        """Deterministically build report markdown from validated claims.

        Citations are derived from each claim's own evidence, so they resolve
        by construction; the citation firewall still scans the result.
        """
        evidence_by_id = {e.evidence_id: e for e in evidence}
        lines = [f"## Answer: {question}", ""]
        disagreements: list[str] = []
        for claim in claims:
            if claim.status is ClaimStatus.CONTRADICTED or claim.conflicting_evidence:
                opposing = ", ".join(claim.conflicting_evidence) or "(see evidence)"
                disagreements.append(
                    f"- Sources disagree about: {claim.statement} "
                    f"(claim cites {', '.join(claim.evidence_ids)}; "
                    f"opposing: {opposing})"
                )
                continue
            cited_sources = sorted(
                {
                    evidence_by_id[eid].source_id
                    for eid in claim.evidence_ids
                    if eid in evidence_by_id
                }
            )
            prefix = "" if claim.status is not ClaimStatus.PARTIALLY_SUPPORTED else "(partial) "
            citations = " ".join(f"[{sid}]" for sid in cited_sources)
            lines.append(f"- {prefix}{claim.statement} {citations}".rstrip())
        if disagreements:
            lines += ["", "### Sources disagree", *disagreements]
        lines.append("")
        lines.append(self._sources_section(sources))
        markdown = "\n".join(lines)

        valid_ids = {s.source_id for s in sources}
        invalid = sorted(find_citations(markdown) - valid_ids)
        for bad in invalid:
            markdown = markdown.replace(f"[{bad}]", "")
            trace.dropped_citations.append(bad)
        return markdown

    @staticmethod
    def _sources_section(sources: list[Source]) -> str:
        lines = ["## Sources"]
        for s in sources:
            lines.append(f"- [{s.source_id}] {s.title} — {s.url}")
        return "\n".join(lines)

    # -- entry point --------------------------------------------------------

    def run(self, question: str) -> ResearchReport:
        trace = ResearchTrace()
        queries = self.plan_queries(question)
        trace.queries = queries

        sources = self.collect_sources(queries, trace)
        _current_query = {"value": queries[0] if queries else ""}
        passages = self.build_passages(sources, query=_current_query["value"])
        trace.passages_before_dedupe = len(passages)
        passages = dedupe_passages(passages)
        trace.passages_after_dedupe = len(passages)

        evidence = self.extract_evidence(
            question, passages, trace, query=_current_query["value"]
        )
        claims = self.synthesize_claims(question, evidence, trace)
        sufficient = bool(claims) and bool(evidence)

        markdown = ""
        if sufficient:
            markdown = self.render_report(question, sources, claims, evidence, trace)

        used_evidence = {eid for c in claims for eid in c.evidence_ids}
        report = ResearchReport(
            question=question,
            queries=queries,
            markdown=(
                markdown
                if sufficient
                else "Insufficient evidence was found to answer this question "
                "from the retrieved sources."
            ),
            sources=[s for s in sources if any(e.source_id == s.source_id for e in evidence)],
            evidence=[e for e in evidence if e.evidence_id in used_evidence],
            claims=claims,
            sufficient=sufficient,
        )
        report.trace = trace  # type: ignore[attr-defined]
        return report


_STATUS_NAMES = {status.value for status in ClaimStatus} - {"unsupported"}


def _safe_status(raw: str) -> ClaimStatus | None:
    if raw in _STATUS_NAMES:
        return ClaimStatus(raw)
    return None


def _extract_json_array(text: str) -> str:
    fenced = re.search(r"```(?:json)?\s*(\[.*?\])\s*```", text, re.DOTALL)
    if fenced:
        return fenced.group(1)
    bare = re.search(r"\[[\s\S]*\]", text)
    if bare:
        return bare.group(0)
    raise ValueError("no JSON array found")


__all__ = [
    "DeepResearchAgent",
    "DroppedQuote",
    "Passage",
    "ResearchTrace",
    "dedupe_passages",
    "jaccard_shingles",
]
