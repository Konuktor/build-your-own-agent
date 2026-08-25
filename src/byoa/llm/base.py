"""Abstract LLM interface, capabilities, and serialization helpers."""

from __future__ import annotations

import json
from abc import ABC, abstractmethod
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from .errors import LLMError as LLMError  # noqa: PLC0414 - intentional re-export
from .types import LLMResponse, Message, StreamEvent


@dataclass(frozen=True)
class Capabilities:
    """What a model/provider can actually do.

    Agents should consult this instead of assuming every API is identical —
    e.g. do not send tools to a provider whose capabilities say otherwise.
    """

    streaming: bool = True
    tool_calls: bool = True
    structured_output: bool = False
    embeddings: bool = False

    def supports(self, feature: str) -> bool:
        return getattr(self, feature)


class LLM(ABC):
    """Minimal provider-independent interface.

    ``complete`` returns one assistant turn. ``tools`` uses the OpenAI-style
    wire schema::

        {"type": "function", "function": {"name": ..., "description": ..., "parameters": {...}}}

    Implementations must be safe to call repeatedly; statefulness (if any) is
    limited to bookkeeping such as recording requests for tests.
    """

    model: str
    capabilities: Capabilities = Capabilities()

    @abstractmethod
    def complete(
        self,
        messages: Sequence[Message],
        *,
        tools: Sequence[Mapping[str, Any]] | None = None,
        temperature: float = 0.0,
        max_tokens: int | None = None,
    ) -> LLMResponse: ...

    def stream_events(
        self,
        messages: Sequence[Message],
        *,
        tools: Sequence[Mapping[str, Any]] | None = None,
        temperature: float = 0.0,
        max_tokens: int | None = None,
    ) -> Iterator[StreamEvent]:
        """Yield typed incremental events (see StreamEvent).

        Default: degrade gracefully to a single-chunk stream from complete().
        Providers with real SSE support override this.
        """
        response = self.complete(
            messages, tools=tools, temperature=temperature, max_tokens=max_tokens
        )
        if response.message.text():
            yield StreamEvent(type="text_delta", text=response.message.text())
        yield StreamEvent(type="finish", finish_reason=response.finish_reason)

    def stream(
        self,
        messages: Sequence[Message],
        *,
        tools: Sequence[Mapping[str, Any]] | None = None,
        temperature: float = 0.0,
        max_tokens: int | None = None,
    ) -> Iterator[str]:
        """Convenience wrapper: yield only text chunks."""
        for event in self.stream_events(
            messages, tools=tools, temperature=temperature, max_tokens=max_tokens
        ):
            if event.type == "text_delta" and event.text:
                yield event.text


def serialize_messages(messages: Sequence[Message]) -> list[dict[str, Any]]:
    """Convert our neutral Messages into OpenAI-compatible dicts."""
    out: list[dict[str, Any]] = []
    for msg in messages:
        entry: dict[str, Any] = {"role": msg.role, "content": msg.content}
        if msg.tool_calls:
            entry["tool_calls"] = [
                {
                    "id": call.id,
                    "type": "function",
                    "function": {
                        "name": call.name,
                        "arguments": json.dumps(call.arguments),
                    },
                }
                for call in msg.tool_calls
            ]
        if msg.role == "tool":
            entry["tool_call_id"] = msg.tool_call_id
            if msg.name:
                entry["name"] = msg.name
        out.append(entry)
    return out


def parse_tool_calls(raw: Any) -> list[Any]:
    """Pass-through helper kept for symmetry with provider adapters."""
    return list(raw or [])
