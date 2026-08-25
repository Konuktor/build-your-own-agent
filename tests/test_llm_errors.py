"""Error taxonomy: every provider failure maps to a typed, classifiable error."""

from __future__ import annotations

import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from byoa.config import Settings
from byoa.llm import (
    AuthenticationError,
    ContextWindowExceededError,
    LLMError,
    MalformedResponseError,
    Message,
    OpenAICompatLLM,
    RateLimitError,
    TimeoutLLMError,
    TransportError,
)


class _Handler(BaseHTTPRequestHandler):
    status = 200
    body = b'{"choices": [{"message": {"role": "assistant", "content": "ok"}}], "usage": {}}'
    content_type = "application/json"

    def log_message(self, *args: object) -> None:
        pass

    def do_POST(self) -> None:  # noqa: N802
        length = int(self.headers.get("Content-Length", 0))
        if length:
            self.rfile.read(length)
        payload = self.body
        self.send_response(self.status)
        self.send_header("Content-Type", self.content_type)
        self.send_header("Content-Length", str(len(payload)))
        if getattr(self, "retry_after", None):
            self.send_header("Retry-After", str(self.retry_after))
        self.end_headers()
        self.wfile.write(payload)


def make_client(server: HTTPServer) -> OpenAICompatLLM:
    return OpenAICompatLLM(
        Settings(api_key="k", base_url=f"http://127.0.0.1:{server.server_port}", model="m")
    )


@pytest.fixture()
def server_factory():
    servers: list[HTTPServer] = []

    def factory(handler: type[BaseHTTPRequestHandler]) -> HTTPServer:
        httpd = HTTPServer(("127.0.0.1", 0), handler)
        thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        thread.start()
        servers.append(httpd)
        return httpd

    yield factory
    for s in servers:
        s.shutdown()


def test_authentication_error_on_401(server_factory) -> None:
    class H(_Handler):
        status = 401
        body = b'{"error": {"message": "bad key"}}'

    with pytest.raises(AuthenticationError):
        make_client(server_factory(H)).complete([Message(role="user", content="x")])


def test_rate_limit_error_on_429_with_retry_after(server_factory) -> None:
    class H(_Handler):
        status = 429
        body = b"slow down"
        retry_after = 3

    try:
        make_client(server_factory(H)).complete([Message(role="user", content="x")])
        raise AssertionError("expected RateLimitError")
    except RateLimitError as exc:
        assert exc.retry_after_s == 3.0


def test_context_window_exceeded_detected_from_400_body(server_factory) -> None:
    class H(_Handler):
        status = 400
        body = b"this model's maximum context length is 8192 tokens"

    with pytest.raises(ContextWindowExceededError):
        make_client(server_factory(H)).complete([Message(role="user", content="x" * 10)])


def test_generic_4xx_is_permanent_api_status_error(server_factory) -> None:
    from byoa.llm import APIStatusError, is_retryable

    class H(_Handler):
        status = 422
        body = b"unprocessable"

    with pytest.raises(LLMError) as excinfo:
        make_client(server_factory(H)).complete([Message(role="user", content="x")])
    # permanence is policy-relevant: 4xx (other than rate limits) never retries
    assert not is_retryable(excinfo.value)
    assert isinstance(excinfo.value, APIStatusError)


def test_malformed_response_when_body_is_not_json(server_factory) -> None:
    class H(_Handler):
        body = b"<html>not json</html>"

    with pytest.raises(MalformedResponseError):
        make_client(server_factory(H)).complete([Message(role="user", content="x")])


def test_malformed_response_when_choices_shape_is_wrong(server_factory) -> None:
    class H(_Handler):
        body = b'{"unexpected": true}'

    with pytest.raises(MalformedResponseError):
        make_client(server_factory(H)).complete([Message(role="user", content="x")])


def test_transport_error_when_connection_refused() -> None:
    client = OpenAICompatLLM(
        Settings(api_key="k", base_url="http://127.0.0.1:9", model="m"), timeout_s=1
    )
    with pytest.raises(TransportError):
        client.complete([Message(role="user", content="x")])


def test_timeout_error_when_server_never_responds(server_factory) -> None:
    class H(_Handler):
        def do_POST(self) -> None:  # noqa: N802
            import time

            time.sleep(5)

    httpd = server_factory(H)
    client = OpenAICompatLLM(
        Settings(api_key="k", base_url=f"http://127.0.0.1:{httpd.server_port}", model="m"),
        timeout_s=0.2,
    )
    with pytest.raises(TimeoutLLMError):
        client.complete([Message(role="user", content="x")])
