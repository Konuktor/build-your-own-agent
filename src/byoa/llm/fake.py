"""A deterministic scripted LLM for tests, demos, and offline use.

The FakeLLM replays a pre-written list of assistant turns. It never touches
the network, which keeps this repository's test suite fast, free, and
deterministic.

Script items (all coerced internally):

- ``"text"``                      plain assistant text
- ``Message``                     full control incl. tool_calls/finish_reason
- ``("tool", {...})``             one tool call
- ``[("t", {...}), ("u", {})]``   several tool calls in one turn
- ``{"tool_calls": [...], "content": ...}`` dict form
- :class:`ScriptedStream`         deterministic stream chunking
- an ``Exception`` instance       raised when the turn is reached (error paths)
- a zero-arg callable             invoked at turn time; return value becomes
                                  the text (enables barrier-synchronized
                                  concurrency tests), may raise

Every request is recorded for assertions; usage is accumulated across turns.
"""

from __future__ import annotations

import itertools
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Union

from .base import LLM, Capabilities
from .types import LLMResponse, Message, StreamEvent, ToolCall, Usage

# Union[] form is required here: forward-referencing ScriptedStream inside a
# PEP-604 union would attempt ``str | type`` at runtime.
ScriptItem = Union[
    Message,
    str,
    dict[str, Any],
    "tuple[str, dict[str, Any]]",
    list[Any],
    Exception,
    "ScriptedStream",
    Callable[[], str],
]


@dataclass
class RecordedRequest:
    """Snapshot of one complete()/stream() call, for assertions in tests."""

    messages: list[Message]
    tools: list[Mapping[str, Any]]
    temperature: float
    max_tokens: int | None


@dataclass(frozen=True)
class ScriptedStream:
    """Script item producing deterministic stream chunks.

    ``complete()`` on this item returns the joined text; streaming yields the
    chunks verbatim so tests can assert exact event sequences.
    """

    chunks: tuple[str, ...]
    finish_reason: str = "stop"


def _coerce(item: ScriptItem) -> Message | ScriptedStream | Exception | _LazyCall:
    if isinstance(item, (Message, ScriptedStream, Exception)):
        return item
    if callable(item):
        # Dynamic item: evaluated lazily at replay time.
        return _LazyCall(item)
    if isinstance(item, str):
        return Message(role="assistant", content=item)
    if isinstance(item, tuple):
        name, args = item
        return scripted_tool_message((name, args))
    if isinstance(item, list):
        return scripted_tool_message(*item)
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


class _LazyCall:
    def __init__(self, fn: Callable[[], str]) -> None:
        self.fn = fn

    def resolve(self) -> Message | Exception:
        try:
            outcome = self.fn()
        except Exception as exc:  # noqa: BLE001 - test-injected failure
            return exc
        return Message(role="assistant", content=str(outcome))


class FakeLLM(LLM):
    """Replays a script of assistant turns; records every request."""

    capabilities = Capabilities(streaming=True, tool_calls=True)

    def __init__(self, script: Iterable[ScriptItem], *, model: str = "fake-model") -> None:
        self._script: list[Message | ScriptedStream | Exception | _LazyCall] = [
            _coerce(item) for item in script
        ]
        self._index = 0
        self.requests: list[RecordedRequest] = []
        self.total_usage = Usage()
        self.model = model

    # -- core ---------------------------------------------------------------

    def _next(self, request: RecordedRequest) -> LLMResponse:
        self.requests.append(request)
        if self._index >= len(self._script):
            raise RuntimeError(
                "FakeLLM script exhausted: the agent asked for more turns than the "
                "test provided. Extend the script or check for unintended loops."
            )
        item = self._script[self._index]
        self._index += 1

        while isinstance(item, _LazyCall):
            resolved = item.resolve()
            if isinstance(resolved, Exception):
                raise resolved
            item = resolved
            if isinstance(item, ScriptedStream):
                break
        if isinstance(item, Exception):
            raise item

        if isinstance(item, ScriptedStream):
            content = "".join(item.chunks)
            self.total_usage += Usage(input_tokens=1, output_tokens=1)
            return LLMResponse(
                message=Message(role="assistant", content=content),
                usage=Usage(input_tokens=1, output_tokens=1),
                model=self.model,
                finish_reason=item.finish_reason,
            )

        self.total_usage += Usage(input_tokens=1, output_tokens=1)
        return LLMResponse(
            message=item,
            usage=Usage(input_tokens=1, output_tokens=1),
            model=self.model,
            finish_reason=("tool_calls" if item.tool_calls else "stop"),
        )

    def complete(
        self,
        messages: Sequence[Message],
        *,
        tools: Sequence[Mapping[str, Any]] | None = None,
        temperature: float = 0.0,
        max_tokens: int | None = None,
    ) -> LLMResponse:
        return self._next(
            RecordedRequest(
                messages=list(messages),
                tools=[dict(t) for t in (tools or [])],
                temperature=temperature,
                max_tokens=max_tokens,
            )
        )

    def stream_events(
        self,
        messages: Sequence[Message],
        *,
        tools: Sequence[Mapping[str, Any]] | None = None,
        temperature: float = 0.0,
        max_tokens: int | None = None,
    ) -> Iterator[StreamEvent]:
        response = self.complete(
            messages, tools=tools, temperature=temperature, max_tokens=max_tokens
        )
        if isinstance(self._script[self._index - 1], ScriptedStream):
            chunks = self._script[self._index - 1].chunks  # type: ignore[union-attr]
            for chunk in chunks:
                yield StreamEvent(type="text_delta", text=chunk)
        elif response.message.text():
            yield StreamEvent(type="text_delta", text=response.message.text())
        yield StreamEvent(type="finish", finish_reason=response.finish_reason)

    # -- introspection ------------------------------------------------------

    @property
    def remaining(self) -> int:
        return len(self._script) - self._index

    def last_request(self) -> RecordedRequest:
        return self.requests[-1]
