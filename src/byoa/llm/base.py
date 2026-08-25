"""Abstract LLM interface plus serialization helpers."""

from __future__ import annotations

import json
from abc import ABC, abstractmethod
from collections.abc import Iterator, Mapping, Sequence
from typing import Any

from .types import LLMResponse, Message


class LLMError(Exception):
    """Raised for transport or protocol failures against a real provider."""


class LLM(ABC):
    """Minimal provider-independent interface.

    ``complete`` returns one assistant turn. ``tools`` uses the OpenAI-style
    wire schema::

        {"type": "function", "function": {"name": ..., "description": ..., "parameters": {...}}}

    Implementations must be safe to call repeatedly; statefulness (if any) is
    limited to bookkeeping such as recording requests for tests.
    """

    model: str

    @abstractmethod
    def complete(
        self,
        messages: Sequence[Message],
        *,
        tools: Sequence[Mapping[str, Any]] | None = None,
        temperature: float = 0.0,
        max_tokens: int | None = None,
    ) -> LLMResponse: ...

    def stream(
        self,
        messages: Sequence[Message],
        *,
        tools: Sequence[Mapping[str, Any]] | None = None,
        temperature: float = 0.0,
        max_tokens: int | None = None,
    ) -> Iterator[str]:
        """Yield output text chunks. Default: fall back to a single chunk."""
        response = self.complete(
            messages, tools=tools, temperature=temperature, max_tokens=max_tokens
        )
        yield response.message.text()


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
