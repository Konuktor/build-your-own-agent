"""Error taxonomy for LLM providers.

Every failure an agent can encounter talking to a provider maps to one of
these types. Callers can make *policy* decisions (retry? abort? shrink
context?) based on type instead of string-matching messages.

Retryability rule of thumb:

- transient (retry with backoff): RateLimitError, TimeoutLLMError,
  TransportError
- permanent (do not retry): everything else — retrying an authentication
  failure or a context-overflow can never succeed unchanged.
"""

from __future__ import annotations

__all__ = [
    "APIStatusError",
    "AuthenticationError",
    "ContextWindowExceededError",
    "LLMError",
    "MalformedResponseError",
    "RateLimitError",
    "TimeoutLLMError",
    "TransportError",
    "UnsupportedCapabilityError",
    "is_retryable",
]


class LLMError(Exception):
    """Base class for all provider-side failures."""


class APIStatusError(LLMError):
    """Provider answered with an HTTP status we map but do not special-case."""

    def __init__(self, status_code: int, message: str) -> None:
        super().__init__(f"HTTP {status_code}: {message}")
        self.status_code = status_code


class AuthenticationError(APIStatusError):
    """401/403 — key missing, wrong, or lacking access. Never retried."""


class RateLimitError(APIStatusError):
    """429 — quota exceeded. Transient; honor ``retry_after_s`` if present."""

    def __init__(self, message: str, *, retry_after_s: float | None = None) -> None:
        super().__init__(429, message)
        self.retry_after_s = retry_after_s


class ContextWindowExceededError(APIStatusError):
    """Request larger than the model's context window. Fix input, not retry."""


class TimeoutLLMError(LLMError):
    """The request exceeded its deadline. Usually transient."""


class TransportError(LLMError):
    """Connection-level failure (DNS, refused, reset mid-stream)."""


class MalformedResponseError(LLMError):
    """Provider replied, but the payload violates the expected protocol."""


class UnsupportedCapabilityError(LLMError):
    """Requested feature the model/provider cannot serve (see Capabilities)."""


def is_retryable(exc: BaseException) -> bool:
    """Policy predicate used by retry logic."""
    if isinstance(exc, (RateLimitError, TimeoutLLMError, TransportError)):
        return True
    return False
