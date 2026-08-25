"""Strategy comparison on fixture conversations with planted sentinels.

Every number here is measured, not asserted from folklore: each strategy is
run against the same conversation and we record what survived.
"""

from __future__ import annotations

from byoa.context import (
    REQUIRED_FACTS,
    FullHistory,
    ImportanceAware,
    LastN,
    MiddleOut,
    RelevanceSelection,
    TokenBudgetStrategy,
    build_fixture_conversation,
    evaluate_all,
    render_table,
)
from byoa.llm import FakeLLM, Message


def default_strategies() -> list[object]:
    return [
        FullHistory(),
        LastN(n=6),
        MiddleOut(max_tokens=1200),
        TokenBudgetStrategy(max_tokens=1200, keep_recent=6),
        ImportanceAware(max_tokens=1200),
        RelevanceSelection(query="deploy code answer language French", k=8),
    ]


def test_canonical_history_is_never_mutated_by_any_strategy() -> None:
    messages = build_fixture_conversation(noise_turns=6)
    snapshot = [m.content for m in messages]
    for strategy in default_strategies():
        strategy.apply(messages)  # type: ignore[attr-defined]
        assert [m.content for m in messages] == snapshot, f"{strategy.name} mutated input"


def test_full_history_keeps_everything_but_costs_the_most() -> None:
    from byoa.context import evaluate_strategy

    messages = build_fixture_conversation(noise_turns=10)
    row = evaluate_strategy(FullHistory(), messages, REQUIRED_FACTS)
    assert row.missing_facts == []
    rows = evaluate_all(default_strategies(), messages, REQUIRED_FACTS)  # type: ignore[arg-type]
    full_row = next(r for r in rows if r.strategy == "full-history")
    assert full_row.est_tokens >= max(r.est_tokens for r in rows) - 1


def test_last_n_drops_the_early_instruction() -> None:
    from byoa.context import evaluate_strategy

    messages = build_fixture_conversation(noise_turns=12)
    row = evaluate_strategy(LastN(n=6), messages, REQUIRED_FACTS)
    assert "French" in row.missing_facts  # the planted early loss


def test_token_budget_without_pins_loses_key_fact() -> None:
    from byoa.context import evaluate_strategy

    messages = build_fixture_conversation(noise_turns=16)
    row = evaluate_strategy(TokenBudgetStrategy(max_tokens=900), messages, REQUIRED_FACTS)
    # The budget view evicted the early tool result holding ORBIT-7.
    assert "ORBIT-7" in row.missing_facts or row.facts_retained == ["French"]


def test_importance_pins_rescue_marked_fact() -> None:
    from byoa.context import evaluate_strategy

    messages = build_fixture_conversation(noise_turns=16)
    # Pin the tool result carrying the deploy code.
    pinned = list(messages)
    for i, message in enumerate(pinned):
        if message.role == "tool" and "ORBIT-7" in (message.content or ""):
            pinned[i] = Message(
                role="tool",
                content="PINNED: " + (message.content or ""),
                tool_call_id=message.tool_call_id,
                name=message.name,
            )
            break

    plain = evaluate_strategy(TokenBudgetStrategy(max_tokens=900), messages, REQUIRED_FACTS)
    pinned_row = evaluate_strategy(ImportanceAware(max_tokens=900), pinned, REQUIRED_FACTS)

    assert "ORBIT-7" not in plain.facts_retained
    assert "ORBIT-7" in pinned_row.facts_retained


def test_relevance_selection_pulls_back_needed_messages() -> None:
    from byoa.context import evaluate_strategy

    messages = build_fixture_conversation(noise_turns=14)
    row = evaluate_strategy(
        RelevanceSelection(query="deploy code ORBIT answer language French", k=8),
        messages,
        REQUIRED_FACTS,
    )
    assert "French" in row.facts_retained
    assert "ORBIT-7" in row.facts_retained
    assert row.dropped_messages > 0  # it did select, not copy everything


def test_summarization_preserves_meaning_but_can_drop_exact_strings() -> None:
    """Failure demo: a summarizer that paraphrases loses the exact code."""
    from byoa.context import TokenBudgetStrategy

    summarizer_llm = FakeLLM(["Earlier the agent read a config; a deploy code was noted."])
    messages = build_fixture_conversation(noise_turns=10)
    strategy = TokenBudgetStrategy(
        max_tokens=800,
        keep_recent=4,
        summarizer=lambda msgs: summarizer_llm.complete([]).message.text(),
    )
    view, stats = strategy.apply(messages)
    assert stats.summarized is True
    joined = "\n".join(m.content or "" for m in view)
    # The paraphrased summary no longer contains the literal sentinel.
    assert "ORBIT-7" not in joined


def test_render_table_includes_loss_column() -> None:
    messages = build_fixture_conversation(noise_turns=8)
    rows = evaluate_all(default_strategies(), messages, REQUIRED_FACTS)  # type: ignore[arg-type]
    table = render_table(rows, budget=1500)
    assert "full-history" in table
    assert "LOST" in table or "French,ORBIT-7" in table
