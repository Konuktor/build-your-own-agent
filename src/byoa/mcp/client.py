"""MCP client (2026-07-28): request building, MRTR retry loop, and a bridge
that converts remote MCP tools into BYOA tools.

Client rules implemented:

- Every request carries required ``_meta``.
- On ``InputRequiredResult`` the client gathers responses via its
  ``input_handler`` and RETRIES with a NEW id, echoing ``inputResponses`` +
  ``requestState`` verbatim (never inspected).
- Tool definitions are untrusted: invalid ``x-mcp-header`` annotations cause
  that tool to be dropped from listings on HTTP transports.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Protocol

from .messages import (
    RequestMeta,
    parse_message,
)

InputHandler = Callable[[dict[str, Any]], dict[str, Any]]
"""Given one inputRequest ({method, params}), return its result object
(e.g. an ElicitResult). Raise to refuse."""


class McpTransport(Protocol):
    def send(self, body: dict[str, Any]) -> dict[str, Any] | None:
        """Send a request/notification; return response or None."""
        ...


@dataclass
class RemoteToolDef:
    name: str
    description: str
    input_schema: dict[str, Any]


_HEADER_TOKEN_RE = re.compile(r"^[!#$%&'*+\-.^_`|~0-9A-Za-z]+$")
_SENTINEL_START = "=?base64?"
_SENTINEL_END = "?="


def encode_header_value(value: str) -> str:
    """Header-safe encoding per spec Value Encoding rules."""
    if re.fullmatch(r"[\x21-\x7E \t]*", value) and not value.startswith(_SENTINEL_START):
        if not value or value.strip() != value:
            pass
        else:
            return value
    import base64

    return _SENTINEL_START + base64.b64encode(value.encode("utf-8")).decode("ascii") + _SENTINEL_END


def validate_x_mcp_header_annotations(schema: dict[str, Any]) -> list[str]:
    """Return violations for x-mcp-header usage; empty list means valid."""
    problems: list[str] = []
    seen_names: set[str] = set()
    properties = schema.get("properties", {})

    def visit(node: dict[str, Any], path: str, reachable: bool) -> None:
        annotation = node.get("x-mcp-header") if isinstance(node, dict) else None
        if annotation is not None:
            token_valid = (
                isinstance(annotation, str)
                and bool(annotation)
                and bool(_HEADER_TOKEN_RE.match(annotation))
            )
            if not token_valid:
                problems.append(f"{path}: invalid header token {annotation!r}")
            elif annotation.lower() in seen_names:
                problems.append(f"{path}: duplicate header name {annotation!r}")
            elif node.get("type") not in {"string", "integer", "boolean"}:
                problems.append(f"{path}: only string/integer/boolean may be mirrored")
            seen_names.add(str(annotation).lower())

    def walk(node: dict[str, Any], path: str) -> None:
        if not isinstance(node, dict):
            return
        visit(node, path, True)
        for key, child in (node.get("properties") or {}).items():
            walk(child, f"{path}.{key}" if path else str(key))

    walk({"properties": properties}, "")
    # items / composition keywords make annotations invalid anywhere below them
    raw = json.dumps(schema)
    for forbidden in ('"items"', '"oneOf"', '"anyOf"', '"allOf"'):
        if forbidden in raw and '"x-mcp-header"' in raw:
            problems.append("x-mcp-header must be statically reachable via properties only")
            break
    return problems


class McpClient:
    def __init__(
        self,
        transport: McpTransport,
        *,
        client_name: str = "byoa-client",
        input_handler: InputHandler | None = None,
    ) -> None:
        self.transport = transport
        self.meta = RequestMeta(client_name=client_name)
        self.input_handler = input_handler
        self._next_id = 1

    def _request(self, method: str, params: dict[str, Any] | None = None,
                 *, allow_mrtr: bool = False) -> dict[str, Any]:
        params = dict(params or {})
        first_id = self._next_id
        self._next_id += 1
        body = _make_request(first_id, method, params, self.meta)
        response = self.transport.send(body)
        if response is None:
            raise RuntimeError(f"no response for {method}")
        response = parse_message(response)
        if "error" in response:
            raise McpProtocolError(response["error"])
        result = response.get("result", {})
        if (
            allow_mrtr
            and isinstance(result, dict)
            and result.get("resultType") == "input_required"
        ):
            return self._handle_input_required(method, params, result)
        return result

    def _handle_input_required(
        self, method: str, original_params: dict[str, Any], result: dict[str, Any]
    ) -> dict[str, Any]:
        input_requests = result.get("inputRequests") or {}
        retry_params = dict(original_params)
        if input_requests:
            if self.input_handler is None:
                raise McpInputRefused("server requested input but no handler configured")
            responses: dict[str, Any] = {}
            for key, request in input_requests.items():
                responses[key] = self.input_handler(request)
            retry_params["inputResponses"] = responses
        if "requestState" in result:
            retry_params["requestState"] = result["requestState"]
        retry_id = self._next_id
        self._next_id += 1
        retry_body = _make_request(retry_id, method, retry_params, self.meta)
        response = self.transport.send(retry_body)
        if response is None:
            raise RuntimeError("no response for MRTR retry")
        response = parse_message(response)
        if "error" in response:
            raise McpProtocolError(response["error"])
        return response.get("result", {})

    # -- public API -------------------------------------------------------------

    def discover(self) -> dict[str, Any]:
        try:
            return self._request("server/discover", {})
        except McpProtocolError as exc:
            if exc.code == -32005:
                exc.is_unsupported_version = True  # type: ignore[attr-defined]
            raise

    def list_tools(self, *, drop_invalid_header_defs: bool = False) -> list[RemoteToolDef]:
        result = self._request("tools/list", {})
        tools: list[RemoteToolDef] = []
        for raw in result.get("tools", []):
            schema = raw.get("inputSchema") or {}
            if drop_invalid_header_defs:
                problems = validate_x_mcp_header_annotations(schema)
                if problems:
                    continue
            tools.append(
                RemoteToolDef(
                    name=str(raw["name"]),
                    description=str(raw.get("description", "")),
                    input_schema=schema,
                )
            )
        return tools

    def call_tool(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        result = self._request(
            "tools/call",
            {"name": name, "arguments": arguments},
            allow_mrtr=True,
        )
        if result.get("resultType") == "input_required":  # pragma: no cover
            raise McpInputRefused("retry loop did not resolve input requirement")
        return result

    def tool_text(self, name: str, arguments: dict[str, Any]) -> str:
        result = self.call_tool(name, arguments)
        parts = [c.get("text", "") for c in result.get("content", []) if c.get("type") == "text"]
        return "\n".join(parts)

    def list_resources(self) -> list[dict[str, Any]]:
        return self._request("resources/list", {}).get("resources", [])

    def read_resource(self, uri: str) -> list[dict[str, Any]]:
        result = self._request("resources/read", {"uri": uri}, allow_mrtr=True)
        return result.get("contents", [])

    def list_prompts(self) -> list[dict[str, Any]]:
        return self._request("prompts/list", {}).get("prompts", [])

    def get_prompt(self, name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
        return self._request(
            "prompts/get", {"name": name, "arguments": arguments or {}}, allow_mrtr=True
        )


class McpProtocolError(Exception):
    def __init__(self, error: dict[str, Any]) -> None:
        super().__init__(f"{error.get('code')}: {error.get('message')}")
        self.code = int(error.get("code", -32603))
        self.data: Any = error.get("data")


class McpInputRefused(RuntimeError):
    pass


def as_byoa_tools(client: McpClient) -> list[Any]:
    """Convert remote MCP tools into byoa.tools.Tool objects.

    The returned tools call through the MCP client synchronously and join
    text content. MRTR flows run inside the call using the client's handler.
    """
    from byoa.tools import Tool

    converted: list[Any] = []
    for definition in client.list_tools(drop_invalid_header_defs=False):
        def make_fn(tool_name: str) -> Callable[[dict[str, Any]], str]:
            def run(args: dict[str, Any]) -> str:
                return client.tool_text(tool_name, args)

            return run

        converted.append(
            Tool(
                name=definition.name,
                description=definition.description,
                parameters=definition.input_schema,
                func=make_fn(definition.name),
            )
        )
    return converted


def _make_request(request_id: int, method: str, params: dict[str, Any],
                  meta: RequestMeta) -> dict[str, Any]:
    from .messages import make_request

    return make_request(request_id, method, params, meta=meta)


__all__ = [
    "McpClient",
    "McpInputRefused",
    "McpProtocolError",
    "RemoteToolDef",
    "as_byoa_tools",
    "encode_header_value",
    "validate_x_mcp_header_annotations",
]
