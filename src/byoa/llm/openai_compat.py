"""HTTP client for any OpenAI-compatible /chat/completions endpoint.

Implemented with the standard library on purpose: the point of this module is
to show that "using a provider" is just HTTP + JSON. Swap ``BYOA_BASE_URL``
and the same code talks to OpenAI, OpenRouter, Ollama, vLLM, llama.cpp, ...

Behavior notes:

- All failures map onto :mod:`byoa.llm.errors` so callers can branch by type.
- ``complete`` honors a RetryPolicy for transient errors (rate limits,
  timeouts, transport). Streaming is never auto-retried: partial output may
  already have been consumed.
- ``stream_events`` implements the SSE delta protocol including tool-call
  argument fragments that must be concatenated per index.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from collections.abc import Iterator, Mapping, Sequence
from typing import Any

from byoa.config import Settings, load_settings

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
)
from .retry import RetryPolicy, run_with_retries
from .types import LLMResponse, Message, StreamEvent, ToolCall, Usage

DEFAULT_TIMEOUT_S = 120.0

_CONTEXT_HINTS = ("context", "maximum", "too many tokens", "token limit")


class OpenAICompatLLM(LLM):
    capabilities = Capabilities(streaming=True, tool_calls=True, structured_output=False)

    def __init__(
        self,
        settings: Settings | None = None,
        *,
        timeout_s: float = DEFAULT_TIMEOUT_S,
        retry_policy: RetryPolicy | None = None,
    ) -> None:
        self.settings = settings or load_settings()
        if not self.settings.model:
            raise TransportError("BYOA_MODEL is not set; cannot select a model.")
        self.model = self.settings.model
        self.timeout_s = timeout_s
        self.retry_policy = retry_policy

    # -- public API ---------------------------------------------------------

    def complete(
        self,
        messages: Sequence[Message],
        *,
        tools: Sequence[Mapping[str, Any]] | None = None,
        temperature: float = 0.0,
        max_tokens: int | None = None,
    ) -> LLMResponse:
        def call() -> LLMResponse:
            return self._complete_once(messages, tools, temperature, max_tokens)

        if self.retry_policy is None:
            return call()
        return run_with_retries(call, policy=self.retry_policy)

    def stream_events(
        self,
        messages: Sequence[Message],
        *,
        tools: Sequence[Mapping[str, Any]] | None = None,
        temperature: float = 0.0,
        max_tokens: int | None = None,
    ) -> Iterator[StreamEvent]:
        yield from self._stream_events_once(messages, tools, temperature, max_tokens)

    # -- completion ---------------------------------------------------------

    def _complete_once(
        self,
        messages: Sequence[Message],
        tools: Sequence[Mapping[str, Any]] | None,
        temperature: float,
        max_tokens: int | None,
    ) -> LLMResponse:
        payload = self._payload(messages, tools, temperature, max_tokens)
        data = self._post(payload)
        try:
            choice = data["choices"][0]
            raw_message = choice["message"]
            finish_reason = choice.get("finish_reason", "stop")
            usage_raw = data.get("usage") or {}
        except (KeyError, IndexError, TypeError) as exc:
            raise MalformedResponseError(
                f"Unexpected response shape from provider: {str(data)[:300]!r}"
            ) from exc

        message = Message(
            role="assistant",
            content=raw_message.get("content"),
            tool_calls=self._parse_tool_calls(raw_message),
        )
        usage = Usage(
            input_tokens=int(usage_raw.get("prompt_tokens", 0)),
            output_tokens=int(usage_raw.get("completion_tokens", 0)),
        )
        return LLMResponse(
            message=message,
            usage=usage,
            model=data.get("model"),
            finish_reason=str(finish_reason),
            raw={"id": data.get("id"), "created": data.get("created")},
        )

    @staticmethod
    def _parse_tool_calls(raw_message: dict[str, Any]) -> list[ToolCall]:
        tool_calls: list[ToolCall] = []
        for raw_call in raw_message.get("tool_calls") or []:
            fn = raw_call.get("function", {})
            arguments = parse_arguments(fn.get("arguments", "{}"))
            tool_calls.append(
                ToolCall(id=raw_call.get("id", ""), name=fn.get("name", ""), arguments=arguments)
            )
        return tool_calls

    # -- streaming ----------------------------------------------------------

    def _stream_events_once(
        self,
        messages: Sequence[Message],
        tools: Sequence[Mapping[str, Any]] | None,
        temperature: float,
        max_tokens: int | None,
    ) -> Iterator[StreamEvent]:
        payload = self._payload(messages, tools, temperature, max_tokens)
        payload["stream"] = True
        response = self._request(payload)
        argument_buffers: dict[int, str] = {}
        emitted_finish = False
        try:
            with response:
                for line in response:
                    decoded = line.decode("utf-8", errors="replace").strip()
                    if not decoded:
                        continue
                    if not decoded.startswith("data:"):
                        raise MalformedResponseError(f"non-SSE line in stream: {decoded[:120]!r}")
                    data_str = decoded[len("data:") :].strip()
                    if data_str == "[DONE]":
                        break
                    try:
                        chunk = json.loads(data_str)
                    except json.JSONDecodeError as exc:
                        raise MalformedResponseError(
                            f"bad JSON chunk: {data_str[:120]!r}"
                        ) from exc

                    choices = chunk.get("choices") or [{}]
                    choice = choices[0] if choices else {}
                    delta = choice.get("delta") or {}

                    piece = delta.get("content")
                    if piece:
                        yield StreamEvent(type="text_delta", text=piece)

                    for fragment in delta.get("tool_calls") or []:
                        index = int(fragment.get("index", 0))
                        function = fragment.get("function") or {}
                        args_piece = function.get("arguments")
                        if args_piece:
                            argument_buffers[index] = (
                                argument_buffers.get(index, "") + str(args_piece)
                            )
                        if fragment.get("id") or function.get("name") or args_piece:
                            # Emit one event per fragment; hosts concatenate
                            # arguments_delta per tool_call_index.
                            yield StreamEvent(
                                type="tool_call_delta",
                                tool_call_index=index,
                                arguments_delta=str(args_piece) if args_piece else "",
                            )

                    provider_finish = choice.get("finish_reason")
                    if provider_finish and not emitted_finish:
                        emitted_finish = True
                        yield StreamEvent(type="finish", finish_reason=provider_finish)
                # Exactly one terminal event per stream, however it ended:
                # explicit finish_reason wins; otherwise synthesize one so
                # consumers can rely on a single finish even on abrupt EOF.
                if not emitted_finish:
                    yield StreamEvent(type="finish", finish_reason=None)
        except TimeoutError as exc:
            raise TimeoutLLMError("stream exceeded timeout") from exc
        except urllib.error.URLError as exc:
            raise TransportError(f"connection lost mid-stream: {exc.reason}") from exc

    # -- transport ----------------------------------------------------------

    def _url(self) -> str:
        return f"{self.settings.base_url}/chat/completions"

    def _headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        # Ollama and some local servers need no auth; only send when present.
        if self.settings.api_key and self.settings.api_key != "unset":
            headers["Authorization"] = f"Bearer {self.settings.api_key}"
        return headers

    def _payload(
        self,
        messages: Sequence[Message],
        tools: Sequence[Mapping[str, Any]] | None,
        temperature: float,
        max_tokens: int | None,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": serialize_messages(messages),
            "temperature": temperature,
        }
        if tools:
            payload["tools"] = list(tools)
            payload["tool_choice"] = "auto"
        if max_tokens is not None:
            payload["max_tokens"] = max_tokens
        return payload

    def _request(self, payload: dict[str, Any]) -> Any:
        request = urllib.request.Request(
            self._url(),
            data=json.dumps(payload).encode("utf-8"),
            headers=self._headers(),
            method="POST",
        )
        try:
            return urllib.request.urlopen(request, timeout=self.timeout_s)
        except urllib.error.HTTPError as exc:
            body = ""
            headers = getattr(exc, "headers", None)
            with exc:
                body = exc.read().decode("utf-8", errors="replace")[:500]
            raise self._map_http_error(
                exc.code, body, _retry_after(headers)
            ) from exc
        except TimeoutError as exc:
            raise TimeoutLLMError(
                f"provider did not answer within {self.timeout_s}s"
            ) from exc
        except urllib.error.URLError as exc:
            reason = getattr(exc, "reason", exc)
            raise TransportError(
                f"cannot reach provider at {self.settings.base_url}: {reason}"
            ) from exc

    def _map_http_error(
        self, status_code: int, body: str, retry_after_s: float | None = None
    ) -> LLMError:
        message = body
        hint_by_status = {
            401: "check BYOA_API_KEY",
            403: "key lacks access to this model",
            404: "check BYOA_BASE_URL (should include /v1) and BYOA_MODEL",
            429: "rate limited",
        }
        lower = body.lower()
        if status_code in (401, 403):
            return AuthenticationError(status_code, f"{message} ({hint_by_status[status_code]})")
        if status_code == 429:
            return RateLimitError(message or "rate limited", retry_after_s=retry_after_s)
        if status_code == 400 and any(h in lower for h in _CONTEXT_HINTS):
            return ContextWindowExceededError(400, f"request exceeds context window: {message}")
        if status_code < 500:
            hint = hint_by_status.get(status_code, "")
        return APIStatusError(status_code, f"{hint} {message}".strip())
        return APIStatusError(status_code, f"server error: {message}")

    def _post(self, payload: dict[str, Any]) -> Any:
        response = self._request(payload)
        with response:
            raw = response.read().decode("utf-8", errors="replace")
        try:
            return json.loads(raw)
        except json.JSONDecodeError as exc:
            raise MalformedResponseError(f"non-JSON provider reply: {raw[:200]!r}") from exc


def _retry_after(headers: Any) -> float | None:
    """Parse the Retry-After header (seconds form) if present."""
    if headers is None:
        return None
    value = headers.get("Retry-After")
    if value is None:
        return None
    try:
        return float(value)
    except ValueError:
        return None


def parse_arguments(raw: str | None) -> dict[str, Any]:
    """Providers send tool arguments as a JSON *string*; parse defensively."""
    if not raw:
        return {}
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        # Malformed JSON becomes a rejected argument set; the agent loop feeds
        # a validation error back to the model so it can correct itself.
        return {"_unparsed": raw}
    return parsed if isinstance(parsed, dict) else {"_unparsed": raw}


def from_env(env: dict[str, str] | None = None, **kwargs: Any) -> OpenAICompatLLM:
    env_map = dict(os.environ if env is None else env)
    return OpenAICompatLLM(load_settings(env_map), **kwargs)
