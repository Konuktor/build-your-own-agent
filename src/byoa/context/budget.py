"""Token budgeting, truncation, and eviction strategies for agent context."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass

from byoa.llm.types import Message

CHARS_PER_TOKEN = 4
PER_MESSAGE_OVERHEAD_TOKENS = 4


def estimate_tokens(text: str) -> int:
    """Cheap deterministic estimate. Real tokenizers exist; the *budgeting*
    logic is what we are learning here."""
    return (len(text) + CHARS_PER_TOKEN - 1) // CHARS_PER_TOKEN


def estimate_message_tokens(message: Message) -> int:
    total = PER_MESSAGE_OVERHEAD_TOKENS + estimate_tokens(message.content or "")
    for call in message.tool_calls:
        total += estimate_tokens(call.name) + estimate_tokens(repr(call.arguments))
    return total


def truncate_middle(text: str, limit: int) -> str:
    """Keep head and tail; cut the middle. Errors usually live at both ends."""
    if len(text) <= limit:
        return text
    removed = len(text) - limit
    keep_head = max(limit * 2 // 3, 1)
    keep_tail = max(limit // 3, 1)
    return f"{text[:keep_head]}\n... [truncated {removed} characters] ...\n{text[-keep_tail:]}"


@dataclass
class ContextStats:
    estimated_input_tokens: int = 0
    truncated_tool_results: int = 0
    dropped_messages: int = 0
    summarized: bool = False


Summarizer = Callable[[Sequence[Message]], str]


class ContextManager:
    """Fits a conversation into a token budget, deterministically.

    Strategy (in order):
    1. Truncate individual oversized tool results to ``tool_output_char_limit``.
    2. If still over budget and a summarizer exists: replace the oldest
       non-system span with one summary user-message.
    3. Otherwise drop the oldest non-system messages, keeping at least the
       most recent ``keep_recent`` messages plus all system messages.
    """

    def __init__(
        self,
        *,
        max_context_tokens: int,
        reserve_for_response: int = 1024,
        keep_recent: int = 6,
        tool_output_char_limit: int = 4_000,
        summarizer: Summarizer | None = None,
    ) -> None:
        self.max_context_tokens = max_context_tokens
        self.reserve_for_response = reserve_for_response
        self.keep_recent = keep_recent
        self.tool_output_char_limit = tool_output_char_limit
        self.summarizer = summarizer

    def budget(self) -> int:
        return self.max_context_tokens - self.reserve_for_response

    def fit(self, messages: Sequence[Message]) -> tuple[list[Message], ContextStats]:
        stats = ContextStats()
        fitted = [self._truncate_tool(m, stats) for m in messages]

        while self._total(fitted) > self.budget():
            droppable_end = max(len(fitted) - self.keep_recent, 0)
            if droppable_end <= _system_count(fitted):
                break
            if self.summarizer is not None and not stats.summarized:
                span = fitted[_system_count(fitted) : droppable_end]
                if span:
                    summary_text = "[context summary]\n" + self.summarizer(span)
                    replacement = Message(role="user", content=summary_text)
                    first = _system_count(fitted)
                    fitted = fitted[:first] + [replacement] + fitted[droppable_end:]
                    stats.summarized = True
                    stats.dropped_messages += len(span)
                    continue
            # Drop half of the droppable prefix each pass.
            first = _system_count(fitted)
            drop_count = max((droppable_end - first + 1) // 2, 1)
            fitted = fitted[:first] + fitted[first + drop_count :]
            stats.dropped_messages += drop_count

        stats.estimated_input_tokens = self._total(fitted)
        return fitted, stats

    def _truncate_tool(self, message: Message, stats: ContextStats) -> Message:
        content = message.content
        if message.role == "tool" and content and len(content) > self.tool_output_char_limit:
            stats.truncated_tool_results += 1
            return Message(
                role="tool",
                content=truncate_middle(content, self.tool_output_char_limit),
                tool_call_id=message.tool_call_id,
                name=message.name,
            )
        return message

    @staticmethod
    def _total(messages: Sequence[Message]) -> int:
        return sum(estimate_message_tokens(m) for m in messages)


def _system_count(messages: Sequence[Message]) -> int:
    count = 0
    for message in messages:
        if message.role == "system":
            count += 1
        else:
            break
    return count
