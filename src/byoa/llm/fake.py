"""A deterministic scripted LLM for tests, demos, and offline use.

The FakeLLM replays a pre-written list of assistant turns. It never touches
the network, which is what keeps this repository's test suite fast, free, and
deterministic — the same property you want when evaluating real agents.
"""

from __future__ import annotations

import itertools
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from .base import LLM
from .types import LLMResponse, Message, ToolCall, Usage

ScriptItem = Message | str | dict[str, Any] | tuple[str, dict[str, Any]]


@dataclass
class RecordedRequest:
    """Snapshot of one complete() call, useful for assertions in tests."""

    messages: list[Message]
    tools: list[Mapping[str, Any]]
    temperature: float
    max_tokens: int | None


def _coerce(item: ScriptItem) -> Message:
    if isinstance(item, Message):
        return item
    if isinstance(item, str):
        return Message(role="assistant", content=item)
    if isinstance(item, list):
        return scripted_tool_message(*item)
    if isinstance(item, tuple):
        name, args = item
        return scripted_tool_message((name, args))
    if isinstance(item, dict):
        calls = [(c["name"], c["arguments"]) for c in item.get("tool_calls", [])]
        msg = scripted_tool_message(*calls)
        msg.content = item.get("content")
        return msg
    raise TypeError(f"Unsupported script item: {type(item)!r}")


def scripted_tool_message(
    *calls: tuple[str, dict[str, Any]], content: str | None = None
) -> Message:
    """Build an assistant message carrying tool calls with stable ids."""
    counter = itertools.count(1)
    tool_calls = [
        ToolCall(id=f"call_{next(counter)}", name=name, arguments=dict(args))
        for name, args in calls
    ]
    return Message(role="assistant", content=content, tool_calls=tool_calls)


class FakeLLM(LLM):
    """Replays a script of assistant turns; records every request."""

    def __init__(self, script: Iterable[ScriptItem], *, model: str = "fake-model") -> None:
        self._script: list[Message] = [_coerce(item) for item in script]
        self._index = 0
        self.requests: list[RecordedRequest] = []
        self.model = model

    def complete(
        self,
        messages: Sequence[Message],
        *,
        tools: Sequence[Mapping[str, Any]] | None = None,
        temperature: float = 0.0,
        max_tokens: int | None = None,
    ) -> LLMResponse:
        self.requests.append(
            RecordedRequest(
                messages=list(messages),
                tools=[dict(t) for t in (tools or [])],
                temperature=temperature,
                max_tokens=max_tokens,
            )
        )
        if self._index >= len(self._script):
            raise RuntimeError(
                "FakeLLM script exhausted: the agent asked for more turns than the "
                "test provided. Extend the script or check for unintended loops."
            )
        message = self._script[self._index]
        self._index += 1
        usage = Usage(input_tokens=1, output_tokens=1)
        return LLMResponse(message=message, usage=usage, model=self.model)

    def stream(
        self,
        messages: Sequence[Message],
        *,
        tools: Sequence[Mapping[str, Any]] | None = None,
        temperature: float = 0.0,
        max_tokens: int | None = None,
    ) -> Iterator[str]:
        response = self.complete(
            messages, tools=tools, temperature=temperature, max_tokens=max_tokens
        )
        text = response.message.text()
        for word in text.split(" "):
            yield word + " "

    @property
    def remaining(self) -> int:
        return len(self._script) - self._index
