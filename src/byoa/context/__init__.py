"""Context engineering: keep the right conversation inside a finite window."""

from .budget import (
    CHARS_PER_TOKEN,
    ContextManager,
    ContextStats,
    estimate_message_tokens,
    estimate_tokens,
    truncate_middle,
)
from .eval import ContextEvalRow, evaluate_all, evaluate_strategy, render_table
from .fixtures import (
    EARLY_INSTRUCTION,
    KEY_FACT,
    REQUIRED_FACTS,
    build_fixture_conversation,
)
from .strategies import (
    FullHistory,
    ImportanceAware,
    LastN,
    MiddleOut,
    RelevanceSelection,
    TokenBudgetStrategy,
    llm_backed_summarizer,
)
from .summarize import Summarizer, make_llm_summarizer

__all__ = [
    "CHARS_PER_TOKEN",
    "EARLY_INSTRUCTION",
    "ContextEvalRow",
    "ContextManager",
    "ContextStats",
    "FullHistory",
    "ImportanceAware",
    "KEY_FACT",
    "LastN",
    "MiddleOut",
    "RelevanceSelection",
    "REQUIRED_FACTS",
    "Summarizer",
    "TokenBudgetStrategy",
    "build_fixture_conversation",
    "estimate_message_tokens",
    "estimate_tokens",
    "evaluate_all",
    "evaluate_strategy",
    "llm_backed_summarizer",
    "make_llm_summarizer",
    "render_table",
    "truncate_middle",
]
