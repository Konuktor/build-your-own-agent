"""JSON-RPC 2.0 message layer for MCP (spec revision 2026-07-28).

Normative facts implemented here:

- Requests carry REQUIRED ``_meta`` fields:
    ``io.modelcontextprotocol/protocolVersion``
    ``io.modelcontextprotocol/clientInfo``
    ``io.modelcontextprotocol/clientCapabilities``
- Results use an explicit ``resultType`` ("complete" | "input_required").
- Servers never initiate JSON-RPC requests; server-to-client needs travel
  inside ``InputRequiredResult`` (MRTR).
- Error codes: -32601 method not found, -32602 invalid params,
  -32603 internal, -32020 HeaderMismatch (Streamable HTTP),
  plus UnsupportedProtocolVersionError (400 on HTTP) which advertises
  ``supported`` versions.

References: https://modelcontextprotocol.io/specification/2026-07-28/
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

PROTOCOL_VERSION = "2026-07-28"
SUPPORTED_VERSIONS = [PROTOCOL_VERSION]

META_PROTOCOL_VERSION = "io.modelcontextprotocol/protocolVersion"
META_CLIENT_INFO = "io.modelcontextprotocol/clientInfo"
META_CLIENT_CAPABILITIES = "io.modelcontextprotocol/clientCapabilities"
META_SERVER_INFO = "io.modelcontextprotocol/serverInfo"

ERROR_METHOD_NOT_FOUND = -32601
ERROR_INVALID_PARAMS = -32602
ERROR_INTERNAL = -32603
ERROR_HEADER_MISMATCH = -32020


class JsonRpcParseError(Exception):
    """A message violated the JSON-RPC framing rules."""


@dataclass
class RequestMeta:
    protocol_version: str = PROTOCOL_VERSION
    client_name: str = "byoa-client"
    client_version: str = "1.0.0"
    client_capabilities: dict[str, Any] = field(default_factory=dict)

    def as_meta(self) -> dict[str, Any]:
        return {
            META_PROTOCOL_VERSION: self.protocol_version,
            META_CLIENT_INFO: {"name": self.client_name, "version": self.client_version},
            META_CLIENT_CAPABILITIES: self.client_capabilities,
        }


def make_request(
    request_id: int | str,
    method: str,
    params: dict[str, Any] | None = None,
    *,
    meta: RequestMeta | None = None,
) -> dict[str, Any]:
    body: dict[str, Any] = {"jsonrpc": "2.0", "id": request_id, "method": method}
    merged: dict[str, Any] = dict(params or {})
    existing_meta = dict(merged.get("_meta") or {})
    existing_meta.update((meta or RequestMeta()).as_meta())
    merged["_meta"] = existing_meta
    body["params"] = merged
    return body


def make_notification(method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
    body: dict[str, Any] = {"jsonrpc": "2.0", "method": method}
    if params:
        body["params"] = params
    return body


def make_result(request_id: int | str, result: dict[str, Any]) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": request_id, "result": {"resultType": "complete", **result}}


def make_error(
    request_id: int | str | None,
    code: int,
    message: str,
    data: dict[str, Any] | None = None,
) -> dict[str, Any]:
    error: dict[str, Any] = {"code": code, "message": message}
    if data is not None:
        error["data"] = data
    body: dict[str, Any] = {"jsonrpc": "2.0", "error": error}
    if request_id is not None:
        body["id"] = request_id
    return body


def make_input_required(
    request_id: int | str,
    input_requests: dict[str, Any] | None,
    request_state: str | None,
) -> dict[str, Any]:
    """InputRequiredResult per MRTR (SEP-2322). At least one field required."""
    if not input_requests and not request_state:
        raise ValueError("InputRequiredResult requires inputRequests or requestState")
    result: dict[str, Any] = {"resultType": "input_required"}
    if input_requests:
        result["inputRequests"] = input_requests
    if request_state:
        result["requestState"] = request_state
    return {"jsonrpc": "2.0", "id": request_id, "result": result}


def parse_message(raw: str | bytes | dict[str, Any]) -> dict[str, Any]:
    if isinstance(raw, dict):
        message = raw
    else:
        try:
            message = json.loads(raw.decode("utf-8") if isinstance(raw, bytes) else raw)
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise JsonRpcParseError(f"invalid JSON-RPC message: {exc}") from exc
    if not isinstance(message, dict) or message.get("jsonrpc") != "2.0":
        raise JsonRpcParseError("missing jsonrpc:2.0 envelope")
    has_method = "method" in message
    has_result_or_error = "result" in message or "error" in message
    if has_method and has_result_or_error:
        raise JsonRpcParseError("message cannot be both request and response")
    if not has_method and not has_result_or_error:
        raise JsonRpcParseError("message has neither method nor result")
    if has_method and "id" not in message and message.get("method") == "notifications/cancelled":
        return message  # the only core client notification (stdio)
    if has_method and "id" not in message:
        # No client-to-server notifications exist in this revision beyond
        # cancellation; still, tolerate unknown notifications generically.
        return message
    return message


__all__ = [
    "ERROR_HEADER_MISMATCH",
    "ERROR_INTERNAL",
    "ERROR_INVALID_PARAMS",
    "ERROR_METHOD_NOT_FOUND",
    "META_CLIENT_CAPABILITIES",
    "META_CLIENT_INFO",
    "META_PROTOCOL_VERSION",
    "META_SERVER_INFO",
    "PROTOCOL_VERSION",
    "SUPPORTED_VERSIONS",
    "JsonRpcParseError",
    "RequestMeta",
    "make_error",
    "make_input_required",
    "make_notification",
    "make_request",
    "make_result",
    "parse_message",
]
