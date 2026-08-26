"""MCP server core (2026-07-28): stateless dispatch over registered
tools/resources/prompts, with MRTR support and HMAC-protected requestState.

Statelessness rules honored here:

- No session storage; every request is self-contained.
- MRTR: a tool handler may return :class:`NeedInput`; the server replies with
  an ``InputRequiredResult``. On retry the client echoes ``inputResponses``
  and ``requestState``; the server verifies HMAC integrity, principal-free
  expiry, and method binding before rehydrating context.

Tool handlers registered via :meth:`register_tool` receive ``(args, ctx)``
where ``ctx`` is a :class:`ToolContext`; returning a :class:`NeedInput`
requests more input from the client.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from byoa.tools import validate_arguments

from .messages import (
    ERROR_INTERNAL,
    ERROR_INVALID_PARAMS,
    ERROR_METHOD_NOT_FOUND,
    META_SERVER_INFO,
    PROTOCOL_VERSION,
    SUPPORTED_VERSIONS,
    make_error,
    make_input_required,
    make_result,
)

STATE_TTL_S = 300


class ProtocolError(Exception):
    """JSON-RPC protocol error raised inside handlers."""

    def __init__(self, code: int, message: str, data: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.data = data


class _UnsupportedVersionError(ProtocolError):
    """Internal alias kept for dispatch readability."""


class UnsupportedProtocolVersion(ProtocolError):
    """Modern error signalling the requested version is not served."""

    def __init__(self, supported: list[str]) -> None:
        # Code from MCP's reserved protocol-error range.
        super().__init__(-32005, "unsupported protocol version", {"supported": supported})
        self.supported = supported


class NeedInput:
    """Returned by tool handlers to trigger an InputRequiredResult."""

    def __init__(
        self,
        input_requests: dict[str, Any],
        context: dict[str, Any],
        *,
        ttl_s: int = STATE_TTL_S,
    ) -> None:
        if not input_requests and not context:
            raise ValueError("NeedInput requires input_requests or context")
        self.input_requests = input_requests
        self.context = context
        self.ttl_s = ttl_s


@dataclass
class ToolContext:
    responses: dict[str, Any] = field(default_factory=dict)
    context: dict[str, Any] = field(default_factory=dict)

    def confirmation(self, key: str) -> dict[str, Any] | None:
        response = self.responses.get(key)
        return response if isinstance(response, dict) else None


@dataclass
class ResourceDef:
    uri: str
    name: str
    description: str = ""
    mime_type: str = "text/plain"
    read: Callable[[str], list[dict[str, Any]]] | None = None


@dataclass
class PromptDef:
    name: str
    description: str = ""
    arguments: list[dict[str, Any]] = field(default_factory=list)
    render: Callable[[dict[str, Any]], list[dict[str, Any]]] | None = None


@dataclass
class RegisteredMcpTool:
    name: str
    description: str
    schema: dict[str, Any]
    fn: Callable[[dict[str, Any], ToolContext], str | NeedInput]


def _tool_error_output(message: str) -> dict[str, Any]:
    return {"content": [{"type": "text", "text": message}], "isError": True}


class McpServer:
    """Transport-independent MCP server. Transports call :meth:`dispatch`."""

    def __init__(
        self,
        *,
        name: str = "byoa-server",
        version: str = "1.0.0",
        instructions: str = "",
        secret_key: bytes | None = None,
    ) -> None:
        self.name = name
        self.version = version
        self.instructions = instructions
        self.secret_key = secret_key or secrets.token_bytes(32)  # noqa: S327 - teaching default
        self.tools: dict[str, RegisteredMcpTool] = {}
        self.resources: dict[str, ResourceDef] = {}
        self.prompts: dict[str, PromptDef] = {}
        self.request_log: list[dict[str, Any]] = []

    # -- registration ---------------------------------------------------------

    def register_tool(
        self,
        name: str,
        *,
        description: str,
        schema: dict[str, Any],
        fn: Callable[[dict[str, Any], ToolContext], str | NeedInput],
    ) -> None:
        self.tools[name] = RegisteredMcpTool(name, description, schema, fn)

    def add_resource(
        self,
        uri: str,
        name: str,
        *,
        description: str = "",
        mime_type: str = "text/plain",
        read: Callable[[str], list[dict[str, Any]]] | None = None,
    ) -> None:
        self.resources[uri] = ResourceDef(uri, name, description, mime_type, read)

    def add_prompt(
        self,
        name: str,
        description: str = "",
        arguments: list[dict[str, Any]] | None = None,
        render: Callable[[dict[str, Any]], list[dict[str, Any]]] | None = None,
    ) -> None:
        self.prompts[name] = PromptDef(name, description, arguments or [], render)

    def capabilities(self) -> dict[str, Any]:
        caps: dict[str, Any] = {
            "tools": {"listChanged": False},
            "resources": {},
            "prompts": {"listChanged": False},
        }
        if not self.tools:
            del caps["tools"]
        if not self.resources:
            del caps["resources"]
        if not self.prompts:
            del caps["prompts"]
        return caps

    # -- dispatch -------------------------------------------------------------

    def dispatch(self, message: dict[str, Any]) -> dict[str, Any] | None:
        """Handle one parsed JSON-RPC message; notifications -> None."""
        method = message.get("method")
        if method is None:
            raise ValueError("servers do not accept JSON-RPC responses")
        if "id" not in message:
            return None  # e.g. notifications/cancelled on stdio: nothing to do

        request_id = message["id"]
        params = message.get("params") or {}
        meta = params.get("_meta") or {}

        try:
            self._require_meta(meta)
        except ProtocolError as exc:
            return make_error(request_id, exc.code, exc.message, exc.data)

        self.request_log.append({"method": method, "params": params})
        handler_name = "_handle_" + method.replace("/", "_")
        handler = getattr(self, handler_name, None)
        if handler is None:
            return make_error(request_id, ERROR_METHOD_NOT_FOUND,
                              f"Method not found: {method}")
        try:
            outcome = handler(params, meta)
        except UnsupportedProtocolVersion as exc:
            return make_error(request_id, exc.code, exc.message, exc.data)
        except ProtocolError as exc:
            return make_error(request_id, exc.code, exc.message, exc.data)
        except Exception as exc:  # noqa: BLE001 - boundary converts to -32603
            return make_error(request_id, ERROR_INTERNAL, f"internal error: {exc}")

        if isinstance(outcome, NeedInput):
            state = self._sign_state(
                {"method": method, "context": outcome.context,
                 "exp": time.time() + outcome.ttl_s}
            )
            requests_field = outcome.input_requests or None
            return make_input_required(request_id, requests_field, state)

        return make_result(request_id, outcome)

    @staticmethod
    def _require_meta(meta: dict[str, Any]) -> None:
        required = (
            "io.modelcontextprotocol/protocolVersion",
            "io.modelcontextprotocol/clientInfo",
            "io.modelcontextprotocol/clientCapabilities",
        )
        missing = [key for key in required if key not in meta]
        if missing:
            raise ProtocolError(ERROR_INVALID_PARAMS,
                                f"missing required _meta fields: {missing}")
        version = meta[required[0]]
        if version not in SUPPORTED_VERSIONS:
            raise UnsupportedProtocolVersion(list(SUPPORTED_VERSIONS))

    # -- discovery --------------------------------------------------------------

    def _handle_server_discover(
        self, _params: dict[str, Any], _meta: dict[str, Any]
    ) -> dict[str, Any]:
        return {
            "supportedVersions": list(SUPPORTED_VERSIONS),
            "capabilities": self.capabilities(),
            "_meta": {META_SERVER_INFO: {"name": self.name, "version": self.version}},
            "instructions": self.instructions,
            "ttlMs": 3_600_000,
            "cacheScope": "public",
        }

    # -- tools ----------------------------------------------------------------------

    def _handle_tools_list(self, _params: dict[str, Any], _meta: dict[str, Any]) -> dict[str, Any]:
        tools = [
            {
                "name": tool.name,
                "description": tool.description,
                "inputSchema": tool.schema,
            }
            for tool in sorted(self.tools.values(), key=lambda t: t.name)
        ]
        return {"tools": tools, "ttlMs": 300_000, "cacheScope": "public"}

    def _handle_tools_call(self, params: dict[str, Any], _meta: dict[str, Any]) -> dict[str, Any]:
        name = params.get("name")
        if not isinstance(name, str) or not name:
            raise ProtocolError(ERROR_INVALID_PARAMS, "tools/call requires string 'name'")
        tool = self.tools.get(name)
        if tool is None:
            raise ProtocolError(ERROR_INVALID_PARAMS, f"Unknown tool: {name}")

        arguments = params.get("arguments") or {}
        errors = validate_arguments(dict(arguments), tool.schema)
        if errors:
            # Input problems the model can fix -> tool execution error (isError).
            return _tool_error_output("; ".join(errors))

        responses = params.get("inputResponses") or {}
        state = params.get("requestState")
        context: dict[str, Any] = {}
        if responses or state:
            verified = self._verify_state(state, expected_method="tools/call")
            context = verified.get("context", {})

        ctx = ToolContext(responses=responses, context=context)
        try:
            outcome = tool.fn(dict(arguments), ctx)
        except ProtocolError:
            raise
        except Exception as exc:  # noqa: BLE001 - business errors are isError:true
            return _tool_error_output(f"{type(exc).__name__}: {exc}")

        if isinstance(outcome, NeedInput):
            return outcome  # type: ignore[return-value]
        return {"content": [{"type": "text", "text": str(outcome)}], "isError": False}

    # -- resources ---------------------------------------------------------------------

    def _handle_resources_list(
        self, _params: dict[str, Any], _meta: dict[str, Any]
    ) -> dict[str, Any]:
        resources = [
            {
                "uri": res.uri,
                "name": res.name,
                "description": res.description,
                "mimeType": res.mime_type,
            }
            for _, res in sorted(self.resources.items())
        ]
        return {"resources": resources, "ttlMs": 300_000, "cacheScope": "public"}

    def _handle_resources_read(
        self, params: dict[str, Any], _meta: dict[str, Any]
    ) -> dict[str, Any]:
        uri_value = params.get("uri")
        resource = (
            self.resources.get(uri_value)
            if isinstance(uri_value, str)
            else None
        )
        if resource is None:
            raise ProtocolError(ERROR_INVALID_PARAMS, "Resource not found",
                                data={"uri": resource and resource.uri or uri_value})
        contents = (
            resource.read(resource.uri)
            if resource.read is not None
            else [{"uri": resource.uri, "mimeType": resource.mime_type,
                   "text": f"(no reader registered for {resource.uri})"}]
        )
        return {"contents": contents, "ttlMs": 60_000, "cacheScope": "private"}

    # -- prompts -------------------------------------------------------------------------

    def _handle_prompts_list(
        self, _params: dict[str, Any], _meta: dict[str, Any]
    ) -> dict[str, Any]:
        prompts = [
            {"name": p.name, "description": p.description, "arguments": p.arguments}
            for p in sorted(self.prompts.values(), key=lambda p: p.name)
        ]
        return {"prompts": prompts, "ttlMs": 600_000, "cacheScope": "public"}

    def _handle_prompts_get(self, params: dict[str, Any], _meta: dict[str, Any]) -> dict[str, Any]:
        name = params.get("name")
        prompt = self.prompts.get(name) if isinstance(name, str) else None
        if prompt is None:
            raise ProtocolError(ERROR_INVALID_PARAMS, f"Invalid prompt name: {name!r}")
        arguments = params.get("arguments") or {}
        missing = [
                a["name"]
                for a in prompt.arguments
                if a.get("required") and a["name"] not in arguments
            ]
        if missing:
            raise ProtocolError(ERROR_INVALID_PARAMS, f"missing arguments: {missing}")
        messages = (
            prompt.render(arguments)
            if prompt.render is not None
            else [{"role": "user",
                   "content": {"type": "text", "text": prompt.description or name}}]
        )
        return {"description": prompt.description, "messages": messages}

    # -- requestState integrity -------------------------------------------------------------

    def _sign_state(self, payload: dict[str, Any]) -> str:
        body = json.dumps(payload, sort_keys=True).encode()
        mac = hmac.new(self.secret_key, body, hashlib.sha256).hexdigest()
        return body.hex() + "." + mac

    def _verify_state(self, state: str | None, *, expected_method: str) -> dict[str, Any]:
        invalid = ProtocolError(ERROR_INVALID_PARAMS, "invalid requestState")
        if not isinstance(state, str):
            raise invalid
        try:
            body_hex, mac = state.rsplit(".", 1)
            body = bytes.fromhex(body_hex)
        except ValueError as exc:
            raise invalid from exc
        expected_mac = hmac.new(self.secret_key, body, hashlib.sha256).hexdigest()
        if not hmac.compare_digest(mac, expected_mac):
            raise invalid
        payload = json.loads(body.decode("utf-8"))
        if payload.get("method") != expected_method:
            raise invalid
        if time.time() > float(payload.get("exp", 0)):
            raise invalid
        return payload


_ = PROTOCOL_VERSION, hashlib  # both used transitively; keep imports honest
