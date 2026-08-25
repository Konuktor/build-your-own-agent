"""Run budgets and loop protection for the agent runtime.

Every limit is observable: hitting one produces a distinct ``stop_reason``
on the result and an explanatory event on the trace. Defaults are
conservative so simple agents behave exactly as in v0.1.
"""

from __future__ import annotations

import json
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field

DEFAULT_MAX_TURNS = 25


@dataclass
class RunLimits:
    """Hard bounds for one agent run. All optional except max_turns."""

    max_turns: int = DEFAULT_MAX_TURNS
    max_tool_calls: int | None = None
    wall_time_s: float | None = None
    max_consecutive_tool_errors: int | None = 4
    # Detect the same (tool, args, output) repeated this many times in a row.
    repeat_window: int | None = 4


@dataclass
class BudgetState:
    """Mutable accounting carried across turns inside a run."""

    started_at: float = field(default_factory=time.monotonic)
    tool_calls_used: int = 0
    consecutive_tool_errors: int = 0
    recent_actions: deque[tuple[str, str, str]] = field(default_factory=lambda: deque(maxlen=8))


def canonical_arguments(arguments: object) -> str:
    """Stable serialization for repetition comparison."""
    try:
        return json.dumps(arguments, sort_keys=True)
    except TypeError:
        return repr(arguments)


def make_repetition_key(name: str, arguments: object, output: str) -> tuple[str, str, str]:
    return (name, canonical_arguments(arguments), output)


Clock = Callable[[], float]


def monotonic_clock() -> Clock:
    return time.monotonic


__all__ = [
    "BudgetState",
    "Clock",
    "RunLimits",
    "canonical_arguments",
    "make_repetition_key",
    "monotonic_clock",
]
