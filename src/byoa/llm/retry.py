"""Bounded retry with deterministic backoff.

Design rules:

- Only *transient* failures retry (`llm.errors.is_retryable`).
- Attempts are hard-capped; after the last attempt the original exception
  propagates.
- Sleeping is injected (`sleep=...`) so tests run instantly and
  deterministically: they record the requested delays instead of waiting.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass

from .errors import LLMError, is_retryable

__all__ = ["Attempt", "RetryExhaustedError", "RetryPolicy", "run_with_retries"]


@dataclass(frozen=True)
class RetryPolicy:
    max_attempts: int = 3
    base_delay_s: float = 0.5
    multiplier: float = 2.0
    max_delay_s: float = 8.0
    sleep: Callable[[float], None] = time.sleep

    def delays(self) -> list[float]:
        """Delays before attempts 2..max_attempts (for tests/teaching)."""
        delays: list[float] = []
        delay = self.base_delay_s
        for _ in range(max(self.max_attempts - 1, 0)):
            delays.append(min(delay, self.max_delay_s))
            delay *= self.multiplier
        return delays


@dataclass
class Attempt:
    index: int  # 1-based
    delay_before_s: float
    outcome: str  # "success" | "retry" | "exhausted"
    error: str = ""


class RetryExhaustedError(LLMError):
    """Raised when every allowed attempt failed with a retryable error."""


def run_with_retries[T](
    fn: Callable[[], T],
    *,
    policy: RetryPolicy,
    should_retry: Callable[[BaseException], bool] = is_retryable,
    on_attempt: Callable[[Attempt], None] | None = None,
) -> T:
    """Execute ``fn`` under ``policy``.

    Non-retryable exceptions propagate immediately. If all attempts fail with
    retryable errors, ``RetryExhaustedError`` is raised from the last one so
    callers keep full causality.
    """
    last_error: BaseException | None = None
    delays = [0.0] + policy.delays()

    for attempt_index in range(1, policy.max_attempts + 1):
        delay = delays[attempt_index - 1]
        if delay > 0:
            policy.sleep(delay)
        try:
            result = fn()
        except BaseException as exc:  # noqa: BLE001 - classified below
            if not should_retry(exc):
                raise
            last_error = exc
            if on_attempt:
                on_attempt(
                    Attempt(attempt_index, delay, "retry", f"{type(exc).__name__}: {exc}")
                )
            continue
        if on_attempt:
            on_attempt(Attempt(attempt_index, delay, "success"))
        return result

    assert last_error is not None
    if on_attempt:
        on_attempt(
            Attempt(policy.max_attempts, delays[-1], "exhausted", repr(last_error))
        )
    raise RetryExhaustedError(
        f"all {policy.max_attempts} attempts failed"
    ) from last_error


