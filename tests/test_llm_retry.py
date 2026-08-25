"""Bounded retries with deterministic, injected backoff."""

from __future__ import annotations

import pytest

from byoa.llm import (
    AuthenticationError,
    RateLimitError,
    RetryExhaustedError,
    RetryPolicy,
    TimeoutLLMError,
    TransportError,
    run_with_retries,
)


class Flaky:
    """Callable failing N times with a given exception, then succeeding."""

    def __init__(self, failures: int, exc: Exception) -> None:
        self.failures = failures
        self.exc = exc
        self.calls = 0

    def __call__(self) -> str:
        self.calls += 1
        if self.calls <= self.failures:
            raise self.exc
        return "ok"


def recorded_sleep() -> tuple[RetryPolicy, list[float]]:
    delays: list[float] = []
    policy = RetryPolicy(max_attempts=4, base_delay_s=0.5, multiplier=2.0, sleep=delays.append)
    return policy, delays


def test_success_after_transient_failures_records_backoff() -> None:
    policy, delays = recorded_sleep()
    flaky = Flaky(failures=2, exc=TimeoutLLMError("slow"))

    assert run_with_retries(flaky, policy=policy) == "ok"
    assert flaky.calls == 3
    # Sleeps happen before each RETRY attempt (not before the first):
    # fail@1 -> sleep .5 -> fail@2 -> sleep 1.0 -> success@3.
    assert [round(d, 3) for d in delays] == [0.5, 1.0]


@pytest.mark.parametrize(
    "exc",
    [
        RateLimitError("429"),
        TimeoutLLMError("deadline"),
        TransportError("conn reset"),
    ],
)
def test_each_retryable_type_is_retried(exc: Exception) -> None:
    policy = RetryPolicy(max_attempts=3, base_delay_s=0.0, sleep=lambda _s: None)
    flaky = Flaky(failures=2, exc=exc)
    assert run_with_retries(flaky, policy=policy) == "ok"


def test_permanent_errors_propagate_immediately_without_retry() -> None:
    policy = RetryPolicy(max_attempts=5, base_delay_s=0.0, sleep=lambda _s: None)
    flaky = Flaky(failures=10, exc=AuthenticationError(401, "bad key"))

    with pytest.raises(AuthenticationError):
        run_with_retries(flaky, policy=policy)
    assert flaky.calls == 1  # no retry on permanent failure


def test_exhaustion_raises_retryexhausted_from_last_cause() -> None:
    policy = RetryPolicy(max_attempts=3, base_delay_s=0.0, sleep=lambda _s: None)
    cause = RateLimitError("still limited")

    with pytest.raises(RetryExhaustedError) as excinfo:
        run_with_retries(Flaky(failures=99, exc=cause), policy=policy)
    assert isinstance(excinfo.value.__cause__, RateLimitError)


def test_attempt_hook_observes_every_transition() -> None:
    events: list[str] = []

    def on_attempt(attempt) -> None:
        events.append((attempt.index, attempt.outcome))

    policy = RetryPolicy(max_attempts=3, base_delay_s=0.0, sleep=lambda _s: None)
    flaky = Flaky(failures=1, exc=TransportError("x"))
    run_with_retries(flaky, policy=policy, on_attempt=on_attempt)

    assert events == [(1, "retry"), (2, "success")]


def test_delays_are_capped_at_max_delay() -> None:
    policy = RetryPolicy(max_attempts=8, base_delay_s=1.0, multiplier=3.0, max_delay_s=2.0)
    assert all(d <= 2.0 for d in policy.delays())
    assert len(policy.delays()) == 7
