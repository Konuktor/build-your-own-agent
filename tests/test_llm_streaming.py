"""Streaming: typed events, tool-call argument accumulation, malformed input,
disconnects — all deterministic."""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from byoa.config import Settings
from byoa.llm import (
    FakeLLM,
    MalformedResponseError,
    Message,
    OpenAICompatLLM,
    ScriptedStream,
    StreamEvent,
    TransportError,
    scripted_tool_message,
)


class SSEHandler(BaseHTTPRequestHandler):
    """Serves a scripted sequence of raw SSE lines."""

    lines: list[str] = []

    def log_message(self, *args: object) -> None:
        pass

    def do_POST(self) -> None:  # noqa: N802
        length = int(self.headers.get("Content-Length", 0))
        self.rfile.read(length)
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        try:
            for line in self.lines:
                self.wfile.write((line + "\n").encode())
        except (BrokenPipeError, ConnectionResetError):
            pass


def stream_client(server: HTTPServer) -> OpenAICompatLLM:
    return OpenAICompatLLM(
        Settings(api_key="k", base_url=f"http://127.0.0.1:{server.server_port}", model="m")
    )


def serve(lines: list[str]) -> HTTPServer:
    handler = type("H", (SSEHandler,), {"lines": lines})
    httpd = HTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd


def chunk(delta: dict, finish: str | None = None) -> str:
    payload = {"choices": [{"delta": delta, "finish_reason": finish}]}
    return "data: " + json.dumps(payload)


def test_text_and_tool_argument_fragments_accumulate() -> None:
    lines = [
        chunk({"role": "assistant", "content": "Hel"}),
        chunk({"content": "lo"}),
        chunk(
            {
                "tool_calls": [
                    {"index": 0, "id": "c1", "function": {"name": "calc", "arguments": '{"a"'}}
                ]
            }
        ),
        chunk({"tool_calls": [{"index": 0, "function": {"arguments": ": 2}"}}]}),
        chunk({}, finish="tool_calls"),
        "data: [DONE]",
    ]
    server = serve(lines)
    events = list(stream_client(server).stream_events([Message(role="user", content="hi")]))

    texts = "".join(e.text or "" for e in events if e.type == "text_delta")
    assert texts == "Hello"

    arg_events = [e for e in events if e.type == "tool_call_delta"]
    assert len(arg_events) == 2
    assert all(e.tool_call_index == 0 for e in arg_events)

    finishes = [e for e in events if e.type == "finish"]
    assert len(finishes) == 1
    assert finishes[0].finish_reason == "tool_calls"


def test_malformed_sse_line_raises_typed_error() -> None:
    server = serve(["this is not sse"])
    with pytest.raises(MalformedResponseError):
        list(stream_client(server).stream_events([Message(role="user", content="x")]))


def test_bad_json_chunk_raises_typed_error() -> None:
    server = serve(["data: {broken json"])
    with pytest.raises(MalformedResponseError):
        list(stream_client(server).stream_events([Message(role="user", content="x")]))


def test_disconnect_mid_stream_still_yields_finish_event() -> None:
    # Server closes the connection without sending [DONE].
    server = serve([chunk({"content": "partial"})])
    client = stream_client(server)

    def kill() -> None:
        server.shutdown()

    events: list[StreamEvent] = []
    for event in client.stream_events([Message(role="user", content="x")]):
        events.append(event)
    _ = kill
    assert events[-1].type == "finish"


def test_transport_error_when_server_refuses_stream() -> None:
    client = OpenAICompatLLM(
        Settings(api_key="k", base_url="http://127.0.0.1:9", model="m"), timeout_s=1
    )
    with pytest.raises(TransportError):
        list(client.stream_events([Message(role="user", content="x")]))


# ---------------------------------------------------------------- FakeLLM


def test_fake_scripted_stream_produces_exact_chunks() -> None:
    # Every consuming call takes one script slot, so use fresh instances.
    messages = [Message(role="user", content="hi")]

    chunks = list(FakeLLM([_STREAM]).stream(messages))
    assert chunks == ["He", "llo ", "world"]

    events = list(FakeLLM([_STREAM]).stream_events(messages))
    assert [e.type for e in events] == ["text_delta", "text_delta", "text_delta", "finish"]
    assert events[-1].finish_reason == "stop"
    # complete() on the same item returns joined text
    assert FakeLLM([_STREAM]).complete(messages).message.text() == "Hello world"


_STREAM = ScriptedStream(chunks=("He", "llo ", "world"), finish_reason="stop")


def test_fake_finish_reason_reflects_tool_calls() -> None:
    llm = FakeLLM([scripted_tool_message(("t", {})), "done"])
    assert llm.complete([Message(role="user", content="a")]).finish_reason == "tool_calls"
    assert llm.complete([Message(role="user", content="b")]).finish_reason == "stop"


def test_fake_llm_accumulates_usage_across_turns() -> None:
    llm = FakeLLM(["one", scripted_tool_message(("t", {})), "two"])
    messages = [Message(role="user", content="x")]
    for _ in range(3):
        llm.complete(messages)
    assert llm.total_usage.input_tokens == 3
    assert llm.total_usage.output_tokens == 3


def test_fake_llm_can_inject_errors_into_the_script() -> None:
    from byoa.llm import RateLimitError

    llm = FakeLLM([RateLimitError("429"), "ok"])
    messages = [Message(role="user", content="x")]
    with pytest.raises(RateLimitError):
        llm.complete(messages)
    assert llm.complete(messages).message.text() == "ok"


def test_capabilities_are_expressed_not_assumed() -> None:
    fake = FakeLLM([])
    assert fake.capabilities.supports("tool_calls")
    assert not fake.capabilities.supports("embeddings")
