"""Tests for the OpenAI-compatible HTTP client using a local HTTP server."""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from byoa.config import Settings
from byoa.llm import LLMError, Message, OpenAICompatLLM, scripted_tool_message


class _Handler(BaseHTTPRequestHandler):
    def log_message(self, *args: object) -> None:  # silence test output
        pass

    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length", 0))
        body = json.loads(self.rfile.read(length))
        self.server.last_request = body  # type: ignore[attr-defined]
        if body.get("stream"):
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            for piece in ("Hel", "lo"):
                chunk = {"choices": [{"delta": {"content": piece}}]}
                self.wfile.write(f"data: {json.dumps(chunk)}\n\n".encode())
            self.wfile.write(b"data: [DONE]\n\n")
            return
        response = {
            "model": "test-model",
            "choices": [
                {
                    "message": {
                        "role": "assistant",
                        "content": None,
                        "tool_calls": [
                            {
                                "id": "tc1",
                                "type": "function",
                                "function": {
                                    "name": "calculator",
                                    "arguments": '{"a": 2, "b": 3}',
                                },
                            }
                        ],
                    }
                }
            ],
            "usage": {"prompt_tokens": 11, "completion_tokens": 7},
        }
        payload = json.dumps(response).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)


@pytest.fixture()
def server() -> HTTPServer:
    httpd = HTTPServer(("127.0.0.1", 0), _Handler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    httpd.last_request = None  # type: ignore[attr-defined]
    yield httpd
    httpd.shutdown()


def _client(base_url: str) -> OpenAICompatLLM:
    return OpenAICompatLLM(
        Settings(api_key="test-key", base_url=base_url.rstrip("/"), model="test-model")
    )


def test_complete_parses_tool_calls(server: HTTPServer) -> None:
    client = _client(f"http://127.0.0.1:{server.server_port}")
    response = client.complete([Message(role="user", content="add")])
    assert response.message.tool_calls[0].arguments == {"a": 2, "b": 3}
    assert response.usage is not None and response.usage.input_tokens == 11

    sent = server.last_request  # type: ignore[attr-defined]
    assert sent["model"] == "test-model"
    assert sent["messages"][0]["role"] == "user"
    assert sent["temperature"] == 0.0


def test_complete_serializes_history_and_tools(server: HTTPServer) -> None:
    client = _client(f"http://127.0.0.1:{server.server_port}/")
    history = [
        Message(role="system", content="be brief"),
        scripted_tool_message(("t", {})),
        Message(role="tool", content="result", tool_call_id="call_1"),
        Message(role="assistant", content="done"),
    ]
    client.complete(history)
    sent = server.last_request  # type: ignore[attr-defined]
    assert sent["messages"][1]["tool_calls"][0]["function"]["name"] == "t"
    assert sent["messages"][2]["tool_call_id"] == "call_1"


def test_stream_parses_sse(server: HTTPServer) -> None:
    client = _client(f"http://127.0.0.1:{server.server_port}")
    chunks = list(client.stream([Message(role="user", content="hi")]))
    assert "".join(chunks) == "Hello"
    assert server.last_request["stream"] is True  # type: ignore[attr-defined]


def test_http_error_is_wrapped_with_hint() -> None:
    class Failing(HTTPServer):
        pass

    class Err(_Handler):
        def do_POST(self) -> None:  # noqa: N802
            self.send_response(401)
            self.end_headers()

    httpd = HTTPServer(("127.0.0.1", 0), Err)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    try:
        with pytest.raises(LLMError, match="BYOA_API_KEY"):
            _client(f"http://127.0.0.1:{httpd.server_port}").complete(
                [Message(role="user", content="x")]
            )
    finally:
        httpd.shutdown()
