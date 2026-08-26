"""MCP from scratch (2026-07-28 revision): JSON-RPC core, server, client,
stdio + Streamable HTTP transports, MRTR, and BYOA-tool bridging.

Implemented against the current specification:
https://modelcontextprotocol.io/specification/2026-07-28/

Security notes (see docs/architecture/mcp.md):
- Tool descriptions/annotations from remote servers are UNTRUSTED.
- requestState passes through clients: HMAC integrity + expiry + method
  binding are verified server-side.
- Streamable HTTP validates mirrored headers against the body (-32020) to
  protect header-routing intermediaries.
"""

from .client import McpClient, McpInputRefused, McpProtocolError, as_byoa_tools
from .messages import (
    PROTOCOL_VERSION,
    JsonRpcParseError,
    RequestMeta,
    make_error,
    make_input_required,
    make_request,
    parse_message,
)
from .server import McpServer, NeedInput, ToolContext

__all__ = [
    "JsonRpcParseError",
    "McpClient",
    "McpInputRefused",
    "McpProtocolError",
    "McpServer",
    "NeedInput",
    "PROTOCOL_VERSION",
    "RequestMeta",
    "parse_message",
    "ToolContext",
    "as_byoa_tools",
    "make_error",
    "make_input_required",
    "make_request",
]
