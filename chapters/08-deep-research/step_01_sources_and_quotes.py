"""Step 1 — Sources, quotes, and the verbatim rule.

Run: python chapters/08-deep-research/step_01_sources_and_quotes.py

The whole chapter rests on this step: evidence is only evidence if the quote
occurs word-for-word (whitespace-tolerant) in a fetched source.
"""

from __future__ import annotations

from byoa.research import (
    Evidence,
    Source,
    quote_in_source,
    validate_citations,
    validate_provenance,
)
from byoa.research.models import Claim, ReportValidationError, ResearchReport


def main() -> None:
    source = Source(
        source_id="S1",
        title="Acme Docs",
        url="fixture://acme/docs",
        text=(
            "The Acme API allows 60 requests per minute per key on the free tier. "
            "Quotas reset every minute."
        ),
    )

    print("verbatim checks:")
    for quote in (
        "60 requests per minute per key",       # exact
        "60  requests\nper minute per key",     # whitespace differs: still OK
        "unlimited requests on all plans",      # fabricated!
    ):
        print(f"  {quote_in_source(quote, source.text)!r:5} <- {quote!r}")

    good_report = ResearchReport(question="What are the limits?")
    good_report.sources = [source]
    good_report.evidence = [
        Evidence(evidence_id="E1", source_id="S1", quote="60 requests per minute per key")
    ]
    good_report.claims = [
        Claim(claim_id="C1", statement="Free tier allows 60 rpm.", evidence_ids=("E1",))
    ]
    validate_provenance(good_report)
    print("\nvalid report passes provenance validation")

    bad_report = ResearchReport(question="q")
    bad_report.sources = [source]
    bad_report.evidence = [
        Evidence(evidence_id="E1", source_id="S1", quote="unlimited requests on all plans")
    ]
    try:
        validate_provenance(bad_report)
    except ReportValidationError as exc:
        print("fabricated report rejected:", exc)

    print("citation firewall:", validate_citations.__doc__)


if __name__ == "__main__":
    main()
