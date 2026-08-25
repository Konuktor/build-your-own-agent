"""Provider-independent LLM layer."""

from .base import LLM, LLMError, serialize_messages
from .fake import FakeLLM, RecordedRequest, ScriptItem, scripted_tool_message
from .openai_compat import OpenAICompatLLM
from .types import (
    LLMResponse,
    Message,
    Role,
    ToolCall,
    Usage,
    assistant,
    system,
    tool_result,
    user,
)

__all__ = [
    "FakeLLM",
    "ScriptItem",
    "LLM",
    "LLMError",
    "LLMResponse",
    "Message",
    "OpenAICompatLLM",
    "RecordedRequest",
    "Role",
    "ToolCall",
    "Usage",
    "assistant",
    "scripted_tool_message",
    "serialize_messages",
    "system",
    "tool_result",
    "user",
]
