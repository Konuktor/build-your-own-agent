"""Provider-independent LLM layer."""

from .base import LLM, Capabilities, serialize_messages
from .errors import (
    APIStatusError,
    AuthenticationError,
    ContextWindowExceededError,
    LLMError,
    MalformedResponseError,
    RateLimitError,
    TimeoutLLMError,
    TransportError,
    UnsupportedCapabilityError,
    is_retryable,
)
from .fake import FakeLLM, RecordedRequest, ScriptedStream, ScriptItem, scripted_tool_message
from .openai_compat import OpenAICompatLLM
from .retry import Attempt, RetryExhaustedError, RetryPolicy, run_with_retries
from .types import (
    FinishReason,
    LLMResponse,
    Message,
    Role,
    StreamEvent,
    ToolCall,
    Usage,
    assistant,
    system,
    tool_result,
    user,
)

__all__ = [
    "APIStatusError",
    "Attempt",
    "AuthenticationError",
    "Capabilities",
    "ContextWindowExceededError",
    "FakeLLM",
    "FinishReason",
    "LLM",
    "LLMError",
    "LLMResponse",
    "MalformedResponseError",
    "Message",
    "OpenAICompatLLM",
    "RateLimitError",
    "RecordedRequest",
    "RetryExhaustedError",
    "RetryPolicy",
    "Role",
    "ScriptItem",
    "ScriptedStream",
    "StreamEvent",
    "TimeoutLLMError",
    "ToolCall",
    "TransportError",
    "UnsupportedCapabilityError",
    "Usage",
    "assistant",
    "is_retryable",
    "run_with_retries",
    "scripted_tool_message",
    "serialize_messages",
    "system",
    "tool_result",
    "user",
]
