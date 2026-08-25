"""HTTP client for any OpenAI-compatible /chat/completions endpoint.

Implemented with the standard library on purpose: the point of this module is
to show that "using a provider" is just HTTP + JSON. Swap ``BYOA_BASE_URL``
and the same code talks to OpenAI, OpenRouter, Ollama, vLLM, llama.cpp, ...
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from collections.abc import Iterator, Mapping, Sequence
from typing import Any

from byoa.config import Settings, load_settings

from .base import LLM, LLMError, serialize_messages
from .types import LLMResponse, Message, ToolCall, Usage

DEFAULT_TIMEOUT_S = 120.0


class OpenAICompatLLM(LLM):
    def __init__(
        self,
        settings: Settings | None = None,
        *,
        timeout_s: float = DEFAULT_TIMEOUT_S,
    ) -> None:
        self.settings = settings or load_settings()
        if not self.settings.model:
            raise LLMError("BYOA_MODEL is not set; cannot select a model.")
        self.model = self.settings.model
        self.timeout_s = timeout_s

    def complete(
        self,
        messages: Sequence[Message],
        *,
        tools: Sequence[Mapping[str, Any]] | None = None,
        temperature: float = 0.0,
        max_tokens: int | None = None,
    ) -> LLMResponse:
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

        data = self._post("/chat/completions", payload)
        try:
            choice = data["choices"][0]
            raw_message = choice["message"]
            usage_raw = data.get("usage") or {}
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMError(f"Unexpected response shape from provider: {data!r}") from exc

        tool_calls: list[ToolCall] = []
        for raw_call in raw_message.get("tool_calls") or []:
            fn = raw_call.get("function", {})
            arguments = _parse_arguments(fn.get("arguments", "{}"))
            tool_calls.append(
                ToolCall(id=raw_call.get("id", ""), name=fn.get("name", ""), arguments=arguments)
            )
        message = Message(
            role="assistant",
            content=raw_message.get("content"),
            tool_calls=tool_calls,
        )
        usage = Usage(
            input_tokens=int(usage_raw.get("prompt_tokens", 0)),
            output_tokens=int(usage_raw.get("completion_tokens", 0)),
        )
        return LLMResponse(message=message, usage=usage, model=data.get("model"))

    def stream(
        self,
        messages: Sequence[Message],
        *,
        tools: Sequence[Mapping[str, Any]] | None = None,
        temperature: float = 0.0,
        max_tokens: int | None = None,
    ) -> Iterator[str]:
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": serialize_messages(messages),
            "temperature": temperature,
            "stream": True,
        }
        if max_tokens is not None:
            payload["max_tokens"] = max_tokens
        response = self._open_stream(payload)
        with response:
            for line in response:
                line = line.decode("utf-8").strip()
                if not line.startswith("data:"):
                    continue
                data_str = line[len("data:") :].strip()
                if data_str == "[DONE]":
                    return
                chunk = json.loads(data_str)
                deltas = chunk.get("choices", [{}])
                delta = deltas[0].get("delta", {}) if deltas else {}
                piece = delta.get("content")
                if piece:
                    yield piece

    def _url(self, path: str) -> str:
        return f"{self.settings.base_url}{path}"

    def _headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        # Ollama and some local servers need no auth; only send when present.
        if self.settings.api_key and self.settings.api_key != "unset":
            headers["Authorization"] = f"Bearer {self.settings.api_key}"
        return headers

    def _request(self, payload: dict[str, Any], *, stream: bool) -> Any:
        request = urllib.request.Request(
            self._url("/chat/completions"),
            data=json.dumps(payload).encode("utf-8"),
            headers=self._headers(),
            method="POST",
        )
        try:
            return urllib.request.urlopen(request, timeout=self.timeout_s)
        except urllib.error.HTTPError as exc:
            body = ""
            with exc:
                body = exc.read().decode("utf-8", errors="replace")[:500]
            hint = {
                401: "check BYOA_API_KEY",
                404: "check BYOA_BASE_URL (should include /v1) and BYOA_MODEL",
                429: "rate limited; retry later",
            }.get(exc.code, "")
            raise LLMError(f"Provider returned HTTP {exc.code}. {hint} Body: {body}") from exc
        except urllib.error.URLError as exc:
            raise LLMError(
                f"Cannot reach provider at {self.settings.base_url}: {exc.reason}"
            ) from exc

    def _post(self, path: str, payload: dict[str, Any]) -> Any:
        assert path == "/chat/completions"
        response = self._request(payload, stream=False)
        with response:
            return json.loads(response.read().decode("utf-8"))

    def _open_stream(self, payload: dict[str, Any]) -> Any:
        return self._request(payload, stream=True)


def _parse_arguments(raw: str | None) -> dict[str, Any]:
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


def from_env(env: dict[str, str] | None = None) -> OpenAICompatLLM:
    env_map = dict(os.environ if env is None else env)
    return OpenAICompatLLM(load_settings(env_map))
