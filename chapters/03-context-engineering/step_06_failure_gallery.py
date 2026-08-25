"""Step 6 — Failure gallery: watch each strategy lose something specific.

Run: python chapters/03-context-engineering/step_06_failure_gallery.py

Every loss below is a real, reproducible bug class from production agents:
the French instruction silently disappearing (model answers English), a
credential evicted right before it's needed, a summary paraphrasing away an
exact token.
"""

from __future__ import annotations

from byoa.context import (
    REQUIRED_FACTS,
    FullHistory,
    ImportanceAware,
    LastN,
    TokenBudgetStrategy,
    build_fixture_conversation,
    evaluate_strategy,
)
from byoa.llm import FakeLLM


def show(name: str, view: list[object], facts: list[str], missing: list[str]) -> None:
    status = "all facts retained" if not missing else f"LOST: {', '.join(missing)}"
    print(f"{name:<22} kept={len(view):>3}  {status}")
    _ = facts


def main() -> None:
    messages = build_fixture_conversation(noise_turns=14)
    pinned = build_fixture_conversation(noise_turns=14, pin_key_fact=True)

    cases = [
        ("full-history", FullHistory(), messages),
        ("last-n(6)", LastN(n=6), messages),
        ("token-budget", TokenBudgetStrategy(max_tokens=900), messages),
        (
            "budget+bad-summary",
            TokenBudgetStrategy(
                max_tokens=900,
                keep_recent=4,
                summarizer=lambda _m: FakeLLM(
                    ["Agent read configs and noise; nothing critical noted."]
                )
                .complete([])
                .message.text(),
            ),
            messages,
        ),
        ("importance-pins", ImportanceAware(max_tokens=900), pinned),
    ]
    for _name, strategy, conversation in cases:
        row = evaluate_strategy(strategy, conversation, REQUIRED_FACTS)  # type: ignore[arg-type]
        show(row.strategy, [None] * row.kept_messages, row.facts_retained, row.missing_facts)

    print(
        "\nLessons:\n"
        "- last-n forgets instructions silently -> check facts, not vibes\n"
        "- budgets evict old-but-critical tool payloads\n"
        "- summaries paraphrase; exact tokens vanish\n"
        "- pins protect only what they mark\n"
        "- measure with sentinels: REQUIRED_FACTS in this fixture"
    )


if __name__ == "__main__":
    main()
