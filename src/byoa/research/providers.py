"""Search and fetch abstractions plus deterministic fixtures.

Real research agents plug into web search APIs; the *pipeline* only needs
the two small protocols defined here. Tests and demos use in-memory
fixtures backed by our own BM25 index — no network, fully deterministic.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from byoa.retrieval import BM25Index


@dataclass(frozen=True)
class SearchResult:
    url: str
    title: str
    snippet: str


class SearchProvider(Protocol):
    def search(self, query: str, *, k: int = 3) -> list[SearchResult]: ...


class Fetcher(Protocol):
    def fetch(self, url: str) -> tuple[str, str] | None:
        """Return (title, text) for a URL, or None if unavailable."""
        ...


# ---------------------------------------------------------------- fixtures

FIXTURE_DOCUMENTS: dict[str, tuple[str, str]] = {
    # url: (title, text)
    "fixture://acme/docs/rate-limits": (
        "Acme Cloud Docs — API Rate Limits",
        "The Acme API allows 60 requests per minute per key on the free tier. "
        "Pro accounts receive 600 requests per minute. When a client exceeds its "
        "quota, the API responds with HTTP 429 and a Retry-After header. "
        "Quotas reset at the top of every minute.",
    ),
    "fixture://acme/blog/latency": (
        "Acme Engineering Blog — Cutting p99 Latency",
        "In March we reduced p99 latency by 40 percent by moving session storage "
        "in-process. The change eliminated one network hop per request. "
        "Median latency stayed flat, which told us the long tail was dominated by "
        "cold caches rather than steady-state load.",
    ),
    "fixture://acme/changelog/2-0": (
        "Acme Changelog — Release 2.0",
        "Release 2.0 introduced regional endpoints in eu-west and us-east. "
        "Requests pinned to a region see round-trip times about 25 percent lower "
        "than global endpoints. Regional endpoints are available on all paid plans.",
    ),
    "fixture://acme/pricing": (
        "Acme Cloud Pricing",
        "The Pro plan costs 49 dollars per month and includes 10 million requests. "
        "Additional requests are billed at 2 dollars per million. The free tier is "
        "rate limited to 60 requests per minute.",
    ),
}


class FixtureSearchProvider:
    """BM25 over fixture documents; returns top-k matching documents."""

    def __init__(self, documents: dict[str, tuple[str, str]] | None = None) -> None:
        self.documents = documents or FIXTURE_DOCUMENTS
        self._index = BM25Index()
        chunks = {
            url: title + "\n" + text for url, (title, text) in self.documents.items()
        }
        self._index.add_documents(chunks)

    def search(self, query: str, *, k: int = 3) -> list[SearchResult]:
        hits = self._index.search(query, k=k)
        results: list[SearchResult] = []
        for hit in hits:
            url = hit.chunk.doc_id
            title, text = self.documents[url]
            snippet = text[:160]
            results.append(SearchResult(url=url, title=title, snippet=snippet))
        return results


class FixtureFetcher:
    """Serves fixture URLs from memory."""

    def __init__(self, documents: dict[str, tuple[str, str]] | None = None) -> None:
        self.documents = documents if documents is not None else FIXTURE_DOCUMENTS

    def fetch(self, url: str) -> tuple[str, str] | None:
        entry = self.documents.get(url)
        return entry


__all__ = [
    "FIXTURE_DOCUMENTS",
    "Fetcher",
    "FixtureFetcher",
    "FixtureSearchProvider",
    "SearchProvider",
    "SearchResult",
]


# ---------------------------------------------------------------------------
# Live fetching with SSRF guards. Opt-in teaching code: never used by tests.
# ---------------------------------------------------------------------------

import ipaddress  # noqa: E402
import socket  # noqa: E402
import urllib.parse  # noqa: E402


class FetchDenied(Exception):
    """A URL was refused by the safety policy before any network I/O."""


class SafeHttpFetcher:
    """HTTP(S)-only fetcher that refuses loopback/private/link-local hosts.

    Threat model (Chapter 08/16): a malicious search result can point at
    http://169.254.169.254/latest/meta-data (cloud metadata), localhost admin
    ports, or file:// URLs. The guard resolves DNS BEFORE connecting and
    rejects private ranges — closing the classic SSRF path.

    Honest boundary: DNS-rebinding and redirects require per-request
    re-validation in production; this baseline documents the mechanism.
    """

    MAX_BYTES = 200_000

    def __init__(self, *, timeout_s: float = 10.0, allowed_hosts: tuple[str, ...] = ()) -> None:
        self.timeout_s = timeout_s
        self.allowed_hosts = allowed_hosts

    def _assert_safe(self, url: str) -> None:
        parsed = urllib.parse.urlparse(url)
        if parsed.scheme not in ("http", "https"):
            raise FetchDenied(f"scheme {parsed.scheme!r} not allowed")
        host = parsed.hostname or ""
        if not host:
            raise FetchDenied("URL has no host")
        if host in self.allowed_hosts:
            return
        try:
            infos = socket.getaddrinfo(host, None)
        except socket.gaierror as exc:
            raise FetchDenied(f"cannot resolve {host!r}") from exc
        for info in infos:
            address = ipaddress.ip_address(info[4][0])
            if (
                address.is_loopback
                or address.is_private
                or address.is_link_local
                or address.is_reserved
                or address.is_multicast
            ):
                raise FetchDenied(f"{host} resolves to non-public {address}")

    def fetch(self, url: str) -> tuple[str, str] | None:
        self._assert_safe(url)
        request = urllib.request.Request(
            url,
            headers={"User-Agent": "byoa-research/0.1"},
        )
        with urllib.request.urlopen(request, timeout=self.timeout_s) as response:
            raw = response.read(self.MAX_BYTES + 1)
            if len(raw) > self.MAX_BYTES:
                raw = raw[: self.MAX_BYTES]
            return url, raw.decode("utf-8", errors="replace")


__all__ = ["FetchDenied", "SafeHttpFetcher"]
