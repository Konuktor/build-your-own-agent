"""Run budgets and caching policies (Section 18).

Budgets bound agent cost along every axis we can measure:
model calls, tool calls, turns, wall time, and total tokens.

Caching is taught through *policy classes*, not a magic decorator:

- ``CompletionCache``   — safe when temperature==0 and prompts are identical
- ``SearchResultCache`` — safe per query until corpus changes
- Tool results          — NEVER cached automatically: tools may be
                          side-effecting; correctness > latency
"""

from __future__ import annotations

import hashlib
import json
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from byoa.llm.types import Usage as Usage


@dataclass(frozen=True)
class BudgetViolation:
    axis: str  # "model_calls" | "tool_calls" | "turns" | "elapsed_s" | "tokens"
    limit: float
    observed: float


@dataclass
class RunBudget:
    max_model_calls: int | None = None
    max_tool_calls: int | None = None
    max_turns: int | None = None
    max_elapsed_s: float | None = None
    max_total_tokens: int | None = None


@dataclass
class BudgetTracker:
    budget: RunBudget = field(default_factory=RunBudget)
    clock: Callable[[], float] = time.monotonic
    model_calls: int = 0
    tool_calls: int = 0
    turns: int = 0
    total_tokens: int = 0
    _started_at: float = field(default_factory=lambda: time.monotonic())

    def __post_init__(self) -> None:
        # Align the start anchor with the injected clock so tests can move
        # time deterministically.
        self._started_at = self.clock()

    def record_model_call(self, usage: object | None = None) -> None:
        self.model_calls += 1
        if usage is not None:
            input_tokens = getattr(usage, "input_tokens", 0) or 0
            output_tokens = getattr(usage, "output_tokens", 0) or 0
            self.total_tokens += input_tokens + output_tokens

    def record_tool_call(self) -> None:
        self.tool_calls += 1

    def record_turn(self) -> None:
        self.turns += 1

    def violation(self) -> BudgetViolation | None:
        b = self.budget
        if b.max_model_calls is not None and self.model_calls > b.max_model_calls:
            return BudgetViolation("model_calls", b.max_model_calls, self.model_calls)
        if b.max_tool_calls is not None and self.tool_calls > b.max_tool_calls:
            return BudgetViolation("tool_calls", b.max_tool_calls, self.tool_calls)
        if b.max_turns is not None and self.turns > b.max_turns:
            return BudgetViolation("turns", b.max_turns, self.turns)
        if b.max_total_tokens is not None and self.total_tokens > b.max_total_tokens:
            return BudgetViolation("tokens", b.max_total_tokens, self.total_tokens)
        if b.max_elapsed_s is not None:
            elapsed = self.clock() - self._started_at
            if elapsed > b.max_elapsed_s:
                return BudgetViolation("elapsed_s", b.max_elapsed_s, elapsed)
        return None

    def snapshot(self) -> dict[str, float]:
        return {
            "model_calls": self.model_calls,
            "tool_calls": self.tool_calls,
            "turns": self.turns,
            "total_tokens": self.total_tokens,
            "elapsed_s": round(self.clock() - self._started_at, 3),
        }


# ------------------------------------------------------------------ caching


def _cache_key(parts: Sequence[object]) -> str:
    blob = json.dumps([_jsonable(p) for p in parts], sort_keys=True).encode()
    return hashlib.sha256(blob).hexdigest()


def _jsonable(obj: object) -> object:
    if isinstance(obj, dict):
        return {str(k): _jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_jsonable(item) for item in obj]
    if isinstance(obj, (str, int, float, bool)) or obj is None:
        return obj
    return repr(obj)


@dataclass
class CompletionCacheStats:
    hits: int = 0
    misses: int = 0


class CompletionCache:
    """Wraps an LLM.complete call for temperature-0 workloads only.

    Refuses to serve from cache when ``temperature != 0`` — sampled outputs
    are supposed to differ. Callers must pass the same message sequence to
    get hits.
    """

    def __init__(self, llm: Any) -> None:
        self.llm = llm
        self.stats = CompletionCacheStats()
        self._store: dict[str, object] = {}

    def complete(
        self,
        messages: Sequence[Any],
        *,
        tools: Sequence[Mapping[str, object]] | None = None,
        temperature: float = 0.0,
        max_tokens: int | None = None,
    ) -> object:
        if temperature != 0.0:
            return self.llm.complete(messages, tools=tools,
                                     temperature=temperature, max_tokens=max_tokens)
        key = _cache_key([messages, tools, temperature, max_tokens])
        if key in self._store:
            self.stats.hits += 1
            return self._store[key]
        self.stats.misses += 1
        response = self.llm.complete(messages, tools=tools,
                                     temperature=temperature, max_tokens=max_tokens)
        self._store[key] = response
        return response


class SearchResultCache:
    """Caches SearchProvider.search(query) results keyed by query text."""

    def __init__(self, provider: Any, *, clock: Callable[[], float] = time.monotonic,
                 ttl_s: float = 3600.0) -> None:
        self.provider = provider
        self.ttl_s = ttl_s
        self.clock = clock
        self._store: dict[str, tuple[float, list[object]]] = {}

    def search(self, query: str, *, k: int = 3) -> list[object]:
        entry = self._store.get(query)
        now = self.clock()
        if entry is not None and now - entry[0] <= self.ttl_s:
            return entry[1]
        results = self.provider.search(query, k=k)
        self._store[query] = (now, results)
        return results


__all__ = [
    "BudgetTracker",
    "BudgetViolation",
    "CompletionCache",
    "RunBudget",
    "SearchResultCache",
]
