"""MCP (2026-07-28) tests: message layer, server dispatch, MRTR with
HMAC-protected requestState, and both transports end-to-end."""

from __future__ import annotations

import pytest

from byoa.mcp import (
    PROTOCOL_VERSION,
    McpClient,
    McpServer,
    NeedInput,
    ToolContext,
    make_error,
    make_request,
    parse_message,
)
from byoa.mcp.messages import (
    ERROR_INVALID_PARAMS,
    ERROR_METHOD_NOT_FOUND,
    JsonRpcParseError,
)


@pytest.fixture()
def server() -> McpServer:
    server = McpServer(name="test-server", instructions="Use tools politely.")

    def delete_file(args: dict[str, object], ctx: ToolContext) -> str | NeedInput:
        if not ctx.responses.get("confirm"):
            return NeedInput(
                input_requests={
                    "confirm": {
                        "method": "elicitation/create",
                        "params": {
                            "mode": "form",
                            "message": f"Delete {args['path']}?",
                            "requestedSchema": {"type": "object", "properties": {}},
                        },
                    }
                },
                context={"path": args["path"]},
            )
        decision = ctx.responses["confirm"]
        if decision.get("action") == "decline":
            raise RuntimeError("user declined deletion")
        return f"deleted {ctx.context.get('path', args['path'])}"

    server.register_tool(
        "delete_file",
        description="Delete a file after explicit confirmation.",
        schema={"type": "object",
                "properties": {"path": {"type": "string"}},
                "required": ["path"]},
        fn=delete_file,
    )
    server.add_resource(
        "doc://readme", "README",
        read=lambda _uri: [{"uri": "doc://readme", "mimeType": "text/plain",
                            "text": "hello from resource"}],
    )
    server.add_prompt(
        "greet",
        description="Greeting template",
        arguments=[{"name": "who", "description": "target", "required": True}],
        render=lambda args: [{"role": "user",
                              "content": {"type": "text",
                                          "text": f"Hello, {args['who']}!"}}],
    )
    return server


class TestMessageLayer:
    def test_request_carries_required_meta(self) -> None:
        body = make_request(1, "tools/list")
        meta = body["params"]["_meta"]
        assert meta["io.modelcontextprotocol/protocolVersion"] == PROTOCOL_VERSION
        assert "clientInfo" in meta["io.modelcontextprotocol/clientInfo"]["name"] or \
            meta["io.modelcontextprotocol/clientInfo"]["name"]

    def test_parse_rejects_bad_envelope(self) -> None:
        for bad in ["not json", "{}", '{"jsonrpc":"1.0","id":1,"method":"x"}']:
            with pytest.raises(JsonRpcParseError):
                parse_message(bad)

    def test_input_required_requires_a_field(self) -> None:
        from byoa.mcp.messages import make_input_required

        with pytest.raises(ValueError):
            make_input_required(1, None, None)


class TestServerDispatch:
    def test_missing_meta_is_invalid_params(self, server: McpServer) -> None:
        raw = {"jsonrpc": "2.0", "id": 7, "method": "tools/list", "params": {}}
        response = server.dispatch(raw)
        assert response is not None
        assert response["error"]["code"] == ERROR_INVALID_PARAMS

    def test_discover_advertises_capabilities(self, server: McpServer) -> None:
        response = server.dispatch(make_request("d-1", "server/discover"))
        assert response is not None
        result = response["result"]
        assert result["resultType"] == "complete"
        assert result["supportedVersions"] == [PROTOCOL_VERSION]
        caps = result["capabilities"]
        assert set(caps) == {"tools", "resources", "prompts"}
        assert result["_meta"]["io.modelcontextprotocol/serverInfo"]["name"] == "test-server"

    def test_unknown_version_gets_unsupported_error(self, server: McpServer) -> None:
        request = make_request(
            2, "server/discover", {},
        )
        request["params"]["_meta"]["io.modelcontextprotocol/protocolVersion"] = "1999-01-01"
        response = server.dispatch(request)
        assert response is not None
        assert response["error"]["code"] == -32005
        assert response["error"]["data"]["supported"] == [PROTOCOL_VERSION]

    def test_unknown_method_is_minus_32601(self, server: McpServer) -> None:
        response = server.dispatch(make_request(3, "no/such"))
        assert response is not None
        assert response["error"]["code"] == ERROR_METHOD_NOT_FOUND

    def test_notifications_return_none(self, server: McpServer) -> None:
        notification = {"jsonrpc": "2.0",
                        "method": "notifications/cancelled",
                        "params": {"requestId": 5}}
        assert server.dispatch(notification) is None


class TestToolsAndMRTR:
    def test_tools_list_shape(self, server: McpServer) -> None:
        response = server.dispatch(make_request(10, "tools/list"))
        tool = response["result"]["tools"][0]  # type: ignore[index]
        assert tool["name"] == "delete_file"
        assert "ttlMs" in response["result"]

    def test_unknown_tool_is_protocol_error(self, server: McpServer) -> None:
        response = server.dispatch(
            make_request(11, "tools/call", {"name": "ghost", "arguments": {}})
        )
        assert response is not None
        assert response["error"]["code"] == ERROR_INVALID_PARAMS

    def test_validation_failure_is_tool_execution_error(self, server: McpServer) -> None:
        response = server.dispatch(make_request(12, "tools/call", {"name": "delete_file"}))
        assert response is not None
        result = response["result"]
        assert result["isError"] is True

    @staticmethod
    def _input_required(server: McpServer) -> tuple[object, dict]:
        response = server.dispatch(
            make_request(20, "tools/call",
                         {"name": "delete_file", "arguments": {"path": "a.txt"}})
        )
        assert response is not None and "result" in response
        result = response["result"]
        assert result["resultType"] == "input_required"
        assert "confirm" in result["inputRequests"]
        assert result["inputRequests"]["confirm"]["method"] == "elicitation/create"
        return response, result

    def test_mrtr_accept_flow(self, server: McpServer) -> None:
        _, first = self._input_required(server)
        retry = make_request(
            21,
            "tools/call",
            {
                "name": "delete_file",
                "arguments": {"path": "a.txt"},
                "inputResponses": {"confirm": {"action": "accept", "content": {}}},
                "requestState": first["requestState"],
            },
        )
        assert retry["id"] != 20  # new id required
        response = server.dispatch(retry)
        text = response["result"]["content"][0]["text"]  # type: ignore[index]
        assert text == "deleted a.txt"

    def test_mrtr_decline_surfaces_tool_error(self, server: McpServer) -> None:
        _, first = self._input_required(server)
        retry = make_request(
            22, "tools/call",
            {
                "name": "delete_file",
                "arguments": {"path": "a.txt"},
                "inputResponses": {"confirm": {"action": "decline"}},
                "requestState": first["requestState"],
            },
        )
        response = server.dispatch(retry)
        result = response["result"]  # type: ignore[index]
        assert result["isError"] is True
        assert "declined" in result["content"][0]["text"]

    def test_tampered_request_state_rejected(self, server: McpServer) -> None:
        _, first = self._input_required(server)
        tampered = dict(first)
        state: str = first["requestState"]
        body_hex, mac = state.rsplit(".", 1)
        forged_body = bytes.fromhex(body_hex).replace(b"a.txt", b"../../etc/passwd")
        tampered_state = forged_body.hex() + "." + mac
        _ = tampered
        retry = make_request(
            23, "tools/call",
            {
                "name": "delete_file",
                "arguments": {"path": "../../etc/passwd"},
                "inputResponses": {"confirm": {"action": "accept"}},
                "requestState": tampered_state,
            },
        )
        response = server.dispatch(retry)
        assert response is not None
        assert response["error"]["code"] == ERROR_INVALID_PARAMS


class TestResourcesPrompts:
    def test_resources_read_roundtrip(self, server: McpServer) -> None:
        listing = server.dispatch(make_request(30, "resources/list"))["result"]  # type: ignore[index]
        assert listing["resources"][0]["uri"] == "doc://readme"
        read = server.dispatch(make_request(31, "resources/read", {"uri": "doc://readme"}))
        content = read["result"]["contents"][0]  # type: ignore[index]
        assert "hello from resource" in content["text"]

    def test_missing_resource_uses_invalid_params_with_uri(self, server: McpServer) -> None:
        response = server.dispatch(make_request(32, "resources/read", {"uri": "doc://none"}))
        error = response["error"]  # type: ignore[index]
        assert error["code"] == ERROR_INVALID_PARAMS
        assert error["data"] == {"uri": "doc://none"}

    def test_prompt_get_renders(self, server: McpServer) -> None:
        response = server.dispatch(make_request(33, "prompts/get",
                                                {"name": "greet", "arguments": {"who": "MCP"}}))
        message = response["result"]["messages"][0]  # type: ignore[index]
        assert message["content"]["text"] == "Hello, MCP!"

    def test_missing_required_argument_rejected(self, server: McpServer) -> None:
        response = server.dispatch(make_request(34, "prompts/get", {"name": "greet"}))
        assert response is not None
        assert response["error"]["code"] == ERROR_INVALID_PARAMS


class TestInProcessClient:
    class Loopback:
        def __init__(self, server: McpServer) -> None:
            self.server = server

        def send(self, body):  # type: ignore[no-untyped-def]
            if "id" not in body:
                self.server.dispatch(body)
                return None
            return self.server.dispatch(body)

    def test_client_full_flow_including_mrtr(self, server: McpServer) -> None:
        def handler(request: dict) -> dict:
            assert request["method"] == "elicitation/create"
            return {"action": "accept", "content": {}}

        client = McpClient(self.Loopback(server), input_handler=handler)
        discovery = client.discover()
        assert "tools" in discovery["capabilities"]
        names = [t.name for t in client.list_tools()]
        assert names == ["delete_file"]
        output = client.tool_text("delete_file", {"path": "b.txt"})
        assert output == "deleted b.txt"

    def test_client_without_handler_raises_refused(self, server: McpServer) -> None:
        client = McpClient(self.Loopback(server))
        with pytest.raises(RuntimeError, match="no handler"):
            client.call_tool("delete_file", {"path": "x"})


class TestErrorHelpers:
    def test_make_error_without_id_allowed(self) -> None:
        body = make_error(None, -32601, "no id case")
        assert "id" not in body
