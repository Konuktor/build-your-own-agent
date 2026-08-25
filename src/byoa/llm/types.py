"""Message and response types shared by every LLM implementation.

These dataclasses are the *lingua franca* of the whole repository. Real
providers use different wire formats; we deliberately keep one small,
provider-neutral shape so agents never depend on a vendor SDK.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

Role = Literal["system", "user", "assistant", "tool"]


@dataclass
class ToolCall:
    """A request from the model to invoke one tool.

    ``id`` is an opaque identifier the host must echo back when returning the
    tool result so the model can pair results with calls.
    """

    id: str
    name: str
    arguments: dict[str, Any]


@dataclass
class Message:
    """One turn in a conversation.

    Roles map to OpenAI-compatible semantics:

    - ``system``  : standing instructions (usually first message)
    - ``user``    : the task / question
    - ``assistant``: model output; may carry ``tool_calls``
    - ``tool``    : the result of exactly one tool call (``tool_call_id`` set)
    """

    role: Role
    content: str | None = None
    tool_calls: list[ToolCall] = field(default_factory=list)
    tool_call_id: str | None = None
    name: str | None = None

    def text(self) -> str:
        return self.content or ""


@dataclass
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0

    def __add__(self, other: Usage) -> Usage:
        return Usage(
            input_tokens=self.input_tokens + other.input_tokens,
            output_tokens=self.output_tokens + other.output_tokens,
        )


FinishReason = str  # "stop" | "length" | "tool_calls" | "content_filter" | provider-specific


@dataclass
class LLMResponse:
    """The model's reply for one completion request.

    ``finish_reason`` uses OpenAI-compatible vocabulary because it is the
    de-facto interchange standard; provider adapters map their native values
    onto it so the rest of the codebase stays vendor-neutral.
    """

    message: Message
    usage: Usage | None = None
    model: str | None = None
    finish_reason: FinishReason = "stop"
    raw: dict[str, object] | None = None  # provider metadata, never required


StreamEventType = str  # "text_delta" | "tool_call_delta" | "finish"


@dataclass(frozen=True)
class StreamEvent:
    """One incremental event from a streaming completion.

    - ``text_delta``      : piece of assistant text (``text`` set)
    - ``tool_call_delta`` : fragment of tool-call arguments (``tool_call_index``
      and ``arguments_delta`` set). Hosts concatenate fragments per index.
    - ``finish``          : terminal event (``finish_reason`` set)
    """

    type: StreamEventType
    text: str | None = None
    tool_call_index: int | None = None
    arguments_delta: str | None = None
    finish_reason: FinishReason | None = None


def user(content: str) -> Message:
    return Message(role="user", content=content)


def system(content: str) -> Message:
    return Message(role="system", content=content)


def assistant(content: str) -> Message:
    return Message(role="assistant", content=content)


def tool_result(call_id: str, content: str, *, name: str | None = None) -> Message:
    return Message(role="tool", content=content, tool_call_id=call_id, name=name)
