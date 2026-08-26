"""Streamable HTTP transport (2026-07-28), server + client, stdlib only.

Implemented per
https://modelcontextprotocol.io/specification/2026-07-28/basic/transports/streamable-http

Server behaviors:
- single MCP endpoint accepting POST; Accept: application/json+text/event-stream
- REQUIRED headers mirrored and validated against the body:
    MCP-Protocol-Version == params._meta[io.../protocolVersion]
    Mcp-Method           == method
    Mcp-Name             == params.name | params.uri (for call/read/get)
  mismatches -> HTTP 400 + JSON-RPC -32020 HeaderMismatch
- Base64 sentinel values (=?base64?..?=) decoded before comparison; values
  matching the sentinel pattern are always encoded by clients.
- notifications -> 202 Accepted (empty body)
- unknown method -> 404 + JSON-RPC -32601
- unsupported version -> 400 + UnsupportedProtocolVersionError w/ supported list
- GET/DELETE -> 405 (legacy-era traffic); Mcp-Session-Id ignored
- Origin allowlist when Origin present (DNS-rebinding defense)

Client behaviors:
- sends required headers incl. x-mcp-header-derived Mcp-Param-{Name}
- encodes unsafe values with the =?base64?..?= sentinel
"""

from __future__ import annotations

import base64
import json
import urllib.error
import urllib.request
from collections.abc import Mapping
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any
from urllib.parse import urlparse

from .client import encode_header_value
from .messages import (
    ERROR_HEADER_MISMATCH,
    ERROR_METHOD_NOT_FOUND,
    META_PROTOCOL_VERSION,
    PROTOCOL_VERSION,
    make_error,
    parse_message,
)
from .server import McpServer

_NAME_METHODS = {"tools/call", "resources/read", "prompts/get"}


def decode_header_value(raw: str) -> str:
    if raw.startswith("=?base64?") and raw.endswith("?="):
        encoded = raw[len("=?base64?") : -len("?=")]
        return base64.b64decode(encoded.encode("ascii")).decode("utf-8")
    return raw


def _needs_sentinel(value: str) -> bool:
    if value.startswith("=?base64?") and value.endswith("?="):
        return True
    return not all(0x20 <= ord(ch) <= 0x7E or ch == "\t" for ch in value)


def build_headers(method: str, params: dict[str, Any],
                  tool_schema: dict[str, Any] | None = None) -> dict[str, str]:
    """Client-side required header construction."""
    meta = (params.get("_meta") or {})
    version = str(meta.get(META_PROTOCOL_VERSION, PROTOCOL_VERSION))
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
        "MCP-Protocol-Version": version,
        "Mcp-Method": encode_header_value(method),
    }
    name_value = params.get("name") if method in _NAME_METHODS else None
    uri_value = params.get("uri") if method in _NAME_METHODS else None
    target = name_value or uri_value
    if isinstance(target, str):
        headers["Mcp-Name"] = (
            encode_header_value(target) if _needs_sentinel(target) else target
        )
    if method == "tools/call" and tool_schema is not None:
        arguments = params.get("arguments") or {}
        for header_name, value in extract_param_headers(tool_schema, arguments).items():
            headers[f"Mcp-Param-{header_name}"] = (
                encode_header_value(value) if _needs_sentinel(str(value)) else str(value)
            )
    return headers


def extract_param_headers(schema: dict[str, Any], arguments: Mapping[str, Any]) -> dict[str, str]:
    """x-mcp-header extraction along statically reachable properties chains."""
    extracted: dict[str, str] = {}
    properties = schema.get("properties", {})
    for key, node in properties.items():
        if not isinstance(node, dict):
            continue
        annotation = node.get("x-mcp-header")
        if annotation and key in arguments and arguments[key] is not None:
            value = arguments[key]
            extracted[str(annotation)] = str(value)
    return extracted


class StreamableHttpServer(HTTPServer):
    mcp_server: McpServer
    allowed_origins: tuple[str, ...]

    def __init__(self, server: McpServer, *, allowed_origins: tuple[str, ...] = ("*",)) -> None:
        self.mcp_server = server
        self.allowed_origins = allowed_origins
        super().__init__(("127.0.0.1", 0), _Handler)


class _Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server: StreamableHttpServer

    def log_message(self, *args: object) -> None:
        pass

    # -- helpers ------------------------------------------------------------

    def _send_json(self, status: int, payload: dict[str, Any] | None) -> None:
        data = b"" if payload is None else json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        if data:
            self.wfile.write(data)

    def _origin_ok(self) -> bool:
        origin = self.headers.get("Origin")
        if origin is None:
            return True
        allowed = getattr(self.server, "allowed_origins", ("*",))
        return "*" in allowed or origin in allowed

    # -- verbs -----------------------------------------------------------------

    def do_GET(self) -> None:  # noqa: N802 - legacy-era traffic
        self._send_json(405, {"error": {"code": -32000, "message": "method not allowed"}})

    do_DELETE = do_GET  # noqa: N815

    def do_POST(self) -> None:  # noqa: N802
        mcp_server: McpServer = self.server.mcp_server

        if urlparse(self.path).path.rstrip("/") != "/mcp":
            self._send_json(404, {"error": {"message": "unknown endpoint"}})
            return
        if not self._origin_ok():
            self._send_json(403, {"error": {"message": "origin rejected"}})
            return
        accept = self.headers.get("Accept", "")
        if "application/json" not in accept or "text/event-stream" not in accept:
            self._send_json(400, {"error": {"message": "Accept must include both types"}})
            return

        length = int(self.headers.get("Content-Length", 0))
        raw = self.rfile.read(length)
        try:
            message = parse_message(raw)
        except Exception as exc:  # noqa: BLE001
            self._send_json(400, {"error": {"message": f"bad framing: {exc}"}})
            return

        # Session-era headers are ignored entirely (no sessions in this era).
        _ = self.headers.get("Mcp-Session-Id")

        if "id" not in message:
            self._send_json(202, None)
            return

        request_id = message["id"]
        params = message.get("params") or {}
        method = str(message.get("method", ""))

        # -- header/body validation -----------------------------------------
        body_version = str((params.get("_meta") or {}).get(META_PROTOCOL_VERSION, ""))
        header_version = self.headers.get("MCP-Protocol-Version", "")
        if not header_version or not body_version:
            return self._reject(request_id, 400, ERROR_HEADER_MISMATCH,
                                "missing MCP-Protocol-Version")
        if header_version != body_version:
            return self._reject(request_id, 400, ERROR_HEADER_MISMATCH,
                                f"header {header_version!r} != body {body_version!r}")
        if header_version not in {PROTOCOL_VERSION}:
            response = make_error(
                request_id, -32005, "unsupported protocol version",
                data={"supported": [PROTOCOL_VERSION]},
            )
            return self._send_json(400, response)

        header_method_raw = self.headers.get("Mcp-Method", "")
        if decode_header_value(header_method_raw) != method:
            return self._reject(request_id, 400, ERROR_HEADER_MISMATCH,
                                f"Mcp-Method mismatch for {method}")

        if method in _NAME_METHODS:
            expected_name = params.get("name") or params.get("uri") or ""
            sent_name = decode_header_value(self.headers.get("Mcp-Name", ""))
            if sent_name != expected_name:
                return self._reject(
                    request_id, 400, ERROR_HEADER_MISMATCH,
                    f"Mcp-Name mismatch: {sent_name!r} != {expected_name!r}",
                )

        # -- dispatch ----------------------------------------------------------
        rpc_response: dict[str, Any] | None = mcp_server.dispatch(message)
        if rpc_response is None:
            self._send_json(202, None)
            return
        rpc_error = rpc_response.get("error")
        if rpc_error and rpc_error.get("code") == ERROR_METHOD_NOT_FOUND:
            return self._send_json(404, rpc_response)
        self._send_json(200, rpc_response)

    def _reject(self, request_id: Any, status: int, code: int, message: str) -> None:
        self._send_json(status, make_error(request_id, code, message))


class HttpTransport:
    """Client-side transport posting to a running StreamableHttpServer."""

    def __init__(self, url: str, timeout_s: float = 15.0) -> None:
        self.url = url
        self.timeout_s = timeout_s
        self.tool_schemas: dict[str, dict[str, Any]] = {}

    def send(self, body: dict[str, Any]) -> dict[str, Any] | None:
        method = str(body.get("method", ""))
        params: dict[str, Any] = body.get("params") or {}
        tool_schema = None
        if method == "tools/call" and isinstance(params.get("name"), str):
            tool_schema = self.tool_schemas.get(str(params["name"]))
        headers = build_headers(method, params, tool_schema=tool_schema)
        request = urllib.request.Request(
            self.url,
            data=json.dumps(body).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout_s) as response:
                if response.status == 202:
                    return None
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            payload = json.loads(exc.read().decode("utf-8") or "{}")
            if "error" in payload:
                return payload  # JSON-RPC errors ride inside HTTP errors
            raise


__all__ = [
    "HttpTransport",
    "StreamableHttpServer",
    "build_headers",
    "decode_header_value",
    "extract_param_headers",
]
