"""Context strategies: interchangeable policies with one interface.

Progression taught here (each fixes the previous one's failure):

    full history      -> simple, explodes cost/window
    last-N            -> cheap, silently forgets early instructions
    token budget      -> bounded, may still drop vital old facts
    middle-out        -> bounded, preserves ends (errors live there)
    summarization     -> compresses history, can lose exact facts
    importance-aware  -> pinned facts survive eviction
    relevance-select  -> only query-relevant messages are sent

INVARIANT for every strategy: fit()/apply() NEVER mutates the input list;
they return a fresh *view*. The canonical conversation is owned by the loop.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass

from byoa.llm import Message

from .budget import ContextManager, ContextStats, estimate_message_tokens
from .summarize import make_llm_summarizer

DEFAULT_PIN_MARKER = "PINNED:"


class ContextStrategy:
    """Common interface so strategies are swappable and measurable."""

    name: str = "strategy"

    def apply(self, messages: Sequence[Message]) -> tuple[list[Message], ContextStats]:
        raise NotImplementedError


def total_tokens(messages: Sequence[Message]) -> int:
    return sum(estimate_message_tokens(m) for m in messages)


@dataclass
class FullHistory(ContextStrategy):
    """Baseline: send everything. Correct, until the window/cost explodes."""

    name: str = "full-history"

    def apply(self, messages: Sequence[Message]) -> tuple[list[Message], ContextStats]:
        return list(messages), ContextStats(estimated_input_tokens=total_tokens(messages))


@dataclass(kw_only=True)
class LastN(ContextStrategy):
    """Keep only the N most recent non-system messages."""

    name: str = "last-n"
    n: int = 6

    def apply(self, messages: Sequence[Message]) -> tuple[list[Message], ContextStats]:
        leading_system = _leading_system(messages)
        head = list(messages[:leading_system])
        tail = list(messages[-self.n :])
        kept = head + tail
        stats = ContextStats(
            estimated_input_tokens=total_tokens(kept),
            dropped_messages=max(len(messages) - len(kept), 0),
        )
        return kept, stats


@dataclass(kw_only=True)
class MiddleOut(ContextStrategy):
    """Token budget; drop from the middle outward, keep head+tail anchors.

    Errors live at the end of outputs; task setup lives at the start.
    """

    name: str = "middle-out"
    max_tokens: int
    keep_head: int = 2
    keep_tail: int = 6

    def apply(self, messages: Sequence[Message]) -> tuple[list[Message], ContextStats]:
        leading = _leading_system(messages)
        msgs = list(messages)
        if total_tokens(msgs) <= self.max_tokens:
            return msgs, ContextStats(estimated_input_tokens=total_tokens(msgs))

        head_end = leading + self.keep_head
        tail_start = max(len(msgs) - self.keep_tail, head_end)

        kept = msgs[:head_end] + msgs[tail_start:]
        # If still over budget, hard-trim the tail further.
        while len(kept) > head_end + 1 and total_tokens(kept) > self.max_tokens:
            del kept[head_end]
        stats = ContextStats(
            estimated_input_tokens=total_tokens(kept),
            dropped_messages=len(messages) - len(kept),
        )
        return kept, stats


class TokenBudgetStrategy(ContextStrategy):
    """Adapter exposing ContextManager under the strategy interface."""

    def __init__(
        self,
        *,
        max_tokens: int,
        keep_recent: int = 6,
        summarizer: Callable[[Sequence[Message]], str] | None = None,
        name: str = "token-budget",
    ) -> None:
        self.name = name
        self._manager = ContextManager(
            max_context_tokens=max_tokens,
            reserve_for_response=0,
            keep_recent=keep_recent,
            summarizer=summarizer,
        )

    def apply(self, messages: Sequence[Message]) -> tuple[list[Message], ContextStats]:
        return self._manager.fit(list(messages))


@dataclass(kw_only=True)
class ImportanceAware(ContextStrategy):
    """Token-budget eviction, but messages carrying ``marker`` survive.

    Convention-over-cleverness: instead of an opaque importance model we use
    an explicit, greppable marker (default 'PINNED:'). Production systems
    replace this with learned scoring; the *mechanism* (protect selected
    messages from eviction) is identical.
    """

    name: str = "importance-pins"
    max_tokens: int
    marker: str = DEFAULT_PIN_MARKER
    keep_recent: int = 6

    def apply(self, messages: Sequence[Message]) -> tuple[list[Message], ContextStats]:
        leading = _leading_system(messages)
        pinned = [m for m in messages[leading:] if self.marker in (m.content or "")]

        base = TokenBudgetStrategy(max_tokens=self.max_tokens, keep_recent=self.keep_recent)
        fitted, stats = base.apply(messages)

        missing = [m for m in pinned if m not in fitted]
        if missing:
            # Re-insert pinned messages right after system prompts.
            rest = [m for m in fitted[leading:] if m not in missing]
            fitted = fitted[:leading] + missing + rest
            stats.dropped_messages = max(stats.dropped_messages - len(missing), 0)
        stats.estimated_input_tokens = total_tokens(fitted)
        return fitted, stats


@dataclass(kw_only=True)
class RelevanceSelection(ContextStrategy):
    """Send only messages relevant to the current query (lexical BM25).

    Reuses Chapter 07's BM25 over message texts. Failure mode is inherited
    too: vocabulary mismatch drops relevant-but-differently-worded context.
    """

    name: str = "relevance-selection"
    query: str
    k: int = 8
    max_tokens: int = 100_000

    def apply(self, messages: Sequence[Message]) -> tuple[list[Message], ContextStats]:
        from byoa.retrieval.bm25 import BM25Index

        leading = _leading_system(messages)
        body = list(messages[leading:])
        if not body:
            return list(messages), ContextStats()

        index = BM25Index()
        from byoa.retrieval.chunking import Chunk

        for position, message in enumerate(body):
            index.add_chunk(Chunk(doc_id=str(position), index=0, text=message.text()))
        hits = index.search(self.query, k=self.k)
        chosen_positions = sorted({int(h.chunk.doc_id) for h in hits})

        kept = list(messages[:leading]) + [body[p] for p in chosen_positions]
        stats = ContextStats(
            estimated_input_tokens=total_tokens(kept),
            dropped_messages=len(body) - len(chosen_positions),
        )
        return kept, stats


def _leading_system(messages: Sequence[Message]) -> int:
    count = 0
    for message in messages:
        if message.role == "system":
            count += 1
        else:
            break
    return count


def llm_backed_summarizer(llm: object) -> Callable[[Sequence[Message]], str]:
    return make_llm_summarizer(llm)
