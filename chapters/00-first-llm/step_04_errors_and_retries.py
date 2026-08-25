"""Step 4 — Errors, retries, and timeouts: failures you can program against.

Run:
    python chapters/00-first-llm/step_04_errors_and_retries.py

Naive approach: catch `Exception`, retry forever, hope. That fails three
ways: permanent errors (bad key) can never recover, transient storms never
end, and string-matching messages breaks across providers. A typed taxonomy
plus a bounded policy fixes all three.
"""

from __future__ import annotations

from byoa.llm import RetryPolicy, TransportError, run_with_retries
from byoa.llm.errors import AuthenticationError, RateLimitError, TimeoutLLMError, is_retryable


def demonstrate_taxonomy() -> None:
    print("=== typed errors -> policy decisions ===")
    examples: list[tuple[Exception, str]] = [
        (AuthenticationError(401, "bad key"), "abort: fix BYOA_API_KEY"),
        (RateLimitError("quota exceeded"), "retry later (transient)"),
        (TimeoutLLMError("deadline exceeded"), "retry with backoff"),
        (TransportError("connection reset"), "retry with backoff"),
    ]
    for exc, decision in examples:
        print(f"  {type(exc).__name__:<22} retry={is_retryable(exc)!s:<5} -> {decision}")


def demonstrate_bounded_retry() -> None:
    print("\n=== bounded retry with recorded backoff ===")
    attempts: list[str] = []
    delays: list[float] = []

    def flaky_provider() -> str:
        attempts.append("call")
        if len(attempts) < 3:
            raise TransportError("connection reset")
        return "finally answered"

    # The sleep function is injected, so this runs instantly and
    # deterministically while still proving the backoff schedule.
    policy = RetryPolicy(
        max_attempts=5,
        base_delay_s=0.2,
        multiplier=2.0,
        sleep=delays.append,
    )
    answer = run_with_retries(flaky_provider, policy=policy)
    print(f"  calls: {len(attempts)}  requested delays: {delays}")
    print(f"  answer: {answer}")

    print("\n=== permanent errors propagate immediately ===")

    def bad_key() -> str:
        raise AuthenticationError(401, "invalid api key")

    try:
        run_with_retries(bad_key, policy=policy)
    except AuthenticationError as exc:
        print(f"  raised after ONE attempt: {exc}")


def main() -> None:
    demonstrate_taxonomy()
    demonstrate_bounded_retry()


if __name__ == "__main__":
    main()
