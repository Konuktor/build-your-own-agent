"""Deterministic comparison of context strategies on fixture conversations.

Metrics per strategy:
    est_tokens      size of the view actually sent to the model
    kept_messages   how much of the conversation survives
    facts_retained  which required sentinel strings appear in the view
    fits_budget     whether the view respects a reference token budget

Numbers come from execution — never hardcode them in docs; regenerate with
scripts/run_context_eval.py.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from byoa.llm import Message

from .budget import ContextStats
from .strategies import ContextStrategy, total_tokens


@dataclass
class ContextEvalRow:
    strategy: str
    est_tokens: int
    kept_messages: int
    original_messages: int
    dropped_messages: int
    facts_retained: list[str]
    missing_facts: list[str]
    truncated_tool_results: int
    summarized: bool

    @property
    def retention_ratio(self) -> float:
        if self.original_messages == 0:
            return 1.0
        return self.kept_messages / self.original_messages


def evaluate_strategy(
    strategy: ContextStrategy,
    messages: Sequence[Message],
    required_facts: Sequence[str],
) -> ContextEvalRow:
    view, stats = strategy.apply(messages)
    joined = "\n".join(m.content or "" for m in view)
    facts_retained = [fact for fact in required_facts if fact in joined]
    missing = [fact for fact in required_facts if fact not in joined]
    return ContextEvalRow(
        strategy=strategy.name,
        est_tokens=stats.estimated_input_tokens or total_tokens(view),
        kept_messages=len(view),
        original_messages=len(messages),
        dropped_messages=stats.dropped_messages,
        facts_retained=facts_retained,
        missing_facts=missing,
        truncated_tool_results=stats.truncated_tool_results,
        summarized=stats.summarized,
    )


def evaluate_all(
    strategies: Sequence[ContextStrategy],
    messages: Sequence[Message],
    required_facts: Sequence[str],
) -> list[ContextEvalRow]:
    return [evaluate_strategy(s, messages, required_facts) for s in strategies]


def render_table(rows: list[ContextEvalRow], *, budget: int | None = None) -> str:
    header = (
        f"{'strategy':<20} {'tokens':>7} {'kept':>5} {'dropped':>8} "
        f"{'facts':<18} {'fits':>5}"
    )
    lines = [header, "-" * len(header)]
    for row in rows:
        facts = ",".join(row.facts_retained) if row.facts_retained else "(none)"
        if row.missing_facts:
            facts += f" LOST:{','.join(row.missing_facts)}"
        fits = "yes" if budget is None or row.est_tokens <= budget else "OVER"
        lines.append(
            f"{row.strategy:<20} {row.est_tokens:>7} {row.kept_messages:>5} "
            f"{row.dropped_messages:>8} {facts:<18} {fits:>5}"
        )
    return "\n".join(lines)


_ = ContextStats  # type re-export convenience
