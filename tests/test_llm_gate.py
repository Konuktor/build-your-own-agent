"""SECTION 00 GATE — realistic fake-provider scenario.

Exercises in one deterministic flow:
  user -> model (429 rate limit -> bounded retry) -> tool call ->
  host validates+executes -> observation -> model -> final response,
with typed finish reasons and real usage accounting.
"""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

from byoa.config import Settings
from byoa.llm import Message, OpenAICompatLLM, RetryPolicy, Usage
from byoa.llm.errors import RateLimitError
from byoa.tools import ToolRegistry, make_tool

TOOL_CALL_BODY = json.dumps(
    {
        "choices": [
            {
                "finish_reason": "tool_calls",
                "message": {
                    "role": "assistant",
                    "content": None,
                    "tool_calls": [
                        {
                            "id": "call_1",
                            "type": "function",
                            "function": {
                                "name": "calculator",
                                "arguments": '{"a": 2, "b": 3, "op": "+"}',
                            },
                        }
                    ],
                },
            }
        ],
        "usage": {"prompt_tokens": 12, "completion_tokens": 4},
    }
)
FINAL_BODY = json.dumps(
    {
        "choices": [
                {
                    "finish_reason": "stop",
                    "message": {"role": "assistant", "content": "2 + 3 = 5"},
                }
            ],
        "usage": {"prompt_tokens": 30, "completion_tokens": 6},
    }
)
RATE_LIMITED = json.dumps({"error": {"message": "slow down"}})


class GateProvider(BaseHTTPRequestHandler):
    request_count = 0

    def log_message(self, *args: object) -> None:
        pass

    def do_POST(self) -> None:  # noqa: N802
        type(self).request_count += 1
        count = type(self).request_count
        length = int(self.headers.get("Content-Length", 0))
        self.rfile.read(length)

        if count == 1:
            body, status = RATE_LIMITED, 429
        elif count == 2:
            body, status = TOOL_CALL_BODY, 200
        else:
            body, status = FINAL_BODY, 200

        payload = body.encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)


def registry() -> ToolRegistry:
    reg = ToolRegistry()

    def calc(args: dict[str, object]) -> str:
        op = str(args["op"])
        a, b = float(args["a"]), float(args["b"])  # type: ignore[arg-type]
        return str({"+": a + b, "-": a - b, "*": a * b}[op])

    schema = {
        "type": "object",
        "properties": {
            "a": {"type": "number"},
            "b": {"type": "number"},
            "op": {"type": "string", "enum": ["+", "-", "*", "/"]},
        },
        "required": ["a", "b", "op"],
    }
    reg.register(make_tool("calculator", "arithmetic", schema, calc))
    return reg


def test_full_round_trip_with_retry_and_usage() -> None:
    httpd = HTTPServer(("127.0.0.1", 0), GateProvider)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    try:
        llm = OpenAICompatLLM(
            Settings(api_key="k", base_url=f"http://127.0.0.1:{httpd.server_port}", model="gate"),
            timeout_s=10,
            # Deterministic backoff: zero delay, capped attempts.
            retry_policy=RetryPolicy(max_attempts=3, base_delay_s=0.0),
        )
        reg = registry()
        messages = [Message(role="user", content="What is 2 + 3?")]

        first = llm.complete(messages, tools=reg.schemas())
        assert first.finish_reason == "tool_calls"
        assert first.usage is not None and first.usage.input_tokens == 12

        call = first.message.tool_calls[0]
        observation = reg.execute(call.name, call.arguments)
        assert observation == "5.0"
        messages.append(first.message)
        messages.append(Message(role="tool", content=observation, tool_call_id=call.id))

        second = llm.complete(messages, tools=reg.schemas())
        assert second.finish_reason == "stop"
        assert second.message.text() == "2 + 3 = 5"

        # The 429 was transparently retried; three provider requests total.
        assert GateProvider.request_count == 3
        total: Usage = first.usage + second.usage  # type: ignore[arg-type]
        assert (total.input_tokens, total.output_tokens) == (42, 10)

        # Retried error was typed, not generic.
        assert issubclass(RateLimitError, Exception)
    finally:
        httpd.shutdown()
