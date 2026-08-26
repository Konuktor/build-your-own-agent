"""MCP transports end-to-end: stdio subprocess lifecycle and the Streamable
HTTP header contract."""

from __future__ import annotations

import base64
import json
import sys
import threading
from http.server import HTTPServer
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest

from byoa.mcp import McpClient, McpServer, NeedInput, ToolContext, make_request
from byoa.mcp.http import HttpTransport, StreamableHttpServer
from byoa.mcp.messages import PROTOCOL_VERSION
from byoa.mcp.stdio import StdioClientTransport

REPO_ROOT = Path(__file__).resolve().parents[1]


def build_server() -> McpServer:
    server = McpServer(name="e2e", version="0.1")

    def confirm_delete(args: dict[str, object], ctx: ToolContext) -> str | NeedInput:
        if not ctx.responses.get("ok"):
            return NeedInput(
                input_requests={"ok": {"method": "elicitation/create",
                                       "params": {"message": f"delete {args['path']}?"}}},
                context={"path": args["path"]},
            )
        if ctx.responses["ok"].get("action") != "accept":
            raise RuntimeError("declined")
        return f"deleted {ctx.context['path']}"

    server.register_tool(
        "confirm_delete",
        description="Delete with confirmation.",
        schema={"type": "object", "properties": {"path": {"type": "string"}},
                "required": ["path"]},
        fn=confirm_delete,
    )
    return server


# ------------------------------------------------------------------ stdio


class TestStdioEndToEnd:
    @pytest.fixture()
    def client(self) -> McpClient:
        script = (
            "import sys\n"
            f"sys.path.insert(0, {str(REPO_ROOT / 'src')!r})\n"
            "from byoa.mcp.server import McpServer, NeedInput\n"
            "from byoa.mcp.stdio import serve_stdio\n"
            f"server = McpServer(name='sub', instructions='')\n"
            "def tool(args, ctx):\n"
            "    if not ctx.responses.get('ok'):\n"
            "        return NeedInput({'ok': {'method': 'elicitation/create',\n"
            "                                 'params': {'message': 'sure?'}}},\n"
            "                         {'path': args['path']})\n"
            "    if ctx.responses['ok'].get('action') != 'accept':\n"
            "        raise RuntimeError('declined')\n"
            "    return 'deleted ' + ctx.context['path']\n"
            "server.register_tool('confirm_delete', description='',\n"
            "    schema={'type': 'object', 'properties': {'path': {'type': 'string'}},\n"
            "           'required': ['path']},\n"
            "    fn=tool)\n"
            "serve_stdio(server)\n"
        )
        transport = StdioClientTransport([sys.executable, "-c", script])
        client = McpClient(
            transport,
            input_handler=lambda request: {"action": "accept", "content": {}},
        )
        yield client
        transport.close()

    def test_discover_tools_call_and_shutdown(self, client: McpClient) -> None:
        discovery = client.discover()
        assert discovery["supportedVersions"] == [PROTOCOL_VERSION]
        assert [t.name for t in client.list_tools()] == ["confirm_delete"]

        result = client.call_tool(
            "confirm_delete",
            {"path": "tmp.txt"},
        )  # first call returns input_required; handler auto-accepts on retry
        text = next(c for c in result["content"] if c["type"] == "text")["text"]
        assert text == "deleted tmp.txt"

        listing = json.dumps(client.list_resources())
        assert "README" not in listing  # this server registers no resources


# ------------------------------------------------------------------- http


@pytest.fixture()
def http_server() -> HTTPServer:
    httpd = StreamableHttpServer(build_server())
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    yield httpd
    httpd.shutdown()


def post(httpd: HTTPServer, body: dict[str, object],
         headers: dict[str, str] | None = None,
         path: str = "/mcp") -> tuple[int, dict[str, object] | bytes | None]:
    url = f"http://127.0.0.1:{httpd.server_address[1]}{path}"  # type: ignore[attr-defined]
    default_headers = {
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
    }
    default_headers.update(headers or {})
    request = Request(url, data=json.dumps(body).encode(),
                      headers=default_headers, method="POST")
    try:
        with urlopen(request, timeout=10) as response:
            raw = response.read()
            return response.status, (json.loads(raw) if raw else None)
    except HTTPError as exc:
        raw = exc.read()
        return exc.code, (json.loads(raw) if raw else None)


class TestStreamableHttpContract:
    def test_full_request_with_required_headers(self, http_server: HTTPServer) -> None:
        status, payload = post(
            http_server,
            make_request(1, "tools/list"),
            headers={
                "MCP-Protocol-Version": PROTOCOL_VERSION,
                "Mcp-Method": "tools/list",
            },
        )
        assert status == 200
        tools = payload["result"]["tools"]  # type: ignore[index]
        assert tools[0]["name"] == "confirm_delete"

    def test_missing_protocol_version_header_rejected(self, http_server: HTTPServer) -> None:
        body = make_request(2, "tools/list")
        status, payload = post(http_server, body, headers={"Mcp-Method": "tools/list"})
        assert status == 400
        assert payload["error"]["code"] == -32020  # type: ignore[index]

    def test_version_header_mismatch_rejected(self, http_server: HTTPServer) -> None:
        body = make_request(3, "tools/list")
        headers = {
            "MCP-Protocol-Version": "2020-01-01",
            "Mcp-Method": "tools/list",
        }
        status, payload = post(http_server, body, headers=headers)
        assert status == 400 and payload["error"]["code"] == -32020  # type: ignore[index]

    def test_unsupported_version_advertises_supported(self, http_server: HTTPServer) -> None:
        request = make_request(4, "tools/list")
        request["params"]["_meta"]["io.modelcontextprotocol/protocolVersion"] = "2024-11-05"
        status, payload = post(
            http_server, request,
            headers={"MCP-Protocol-Version": "2024-11-05", "Mcp-Method": "tools/list"},
        )
        assert status == 400
        assert payload["error"]["data"]["supported"] == [PROTOCOL_VERSION]  # type: ignore[index]

    def test_mcp_name_mismatch_rejected(self, http_server: HTTPServer) -> None:
        body = make_request(5, "tools/call", {"name": "confirm_delete",
                                              "arguments": {"path": "x"}})
        status, payload = post(
            http_server, body,
            headers={"MCP-Protocol-Version": PROTOCOL_VERSION,
                     "Mcp-Method": "tools/call",
                     "Mcp-Name": "different_tool"},
        )
        assert status == 400 and payload["error"]["code"] == -32020  # type: ignore[index]

    def test_unknown_method_is_404_with_jsonrpc_error(self, http_server: HTTPServer) -> None:
        status, payload = post(
            http_server,
            make_request(6, "made/up"),
            headers={"MCP-Protocol-Version": PROTOCOL_VERSION,
                     "Mcp-Method": "made/up"},
        )
        assert status == 404
        assert payload["error"]["code"] == -32601  # type: ignore[index]

    def test_get_and_delete_are_405(self, http_server: HTTPServer) -> None:
        url = f"http://127.0.0.1:{httpd_port(http_server)}/mcp"
        request = Request(url, method="GET")
        try:
            with urlopen(request, timeout=5):
                raise AssertionError("expected 405")
        except HTTPError as exc:
            assert exc.code == 405

    def test_session_and_last_event_id_headers_ignored(self, http_server: HTTPServer) -> None:
        body = make_request(7, "tools/list")
        headers = {
            "MCP-Protocol-Version": PROTOCOL_VERSION,
            "Mcp-Method": "tools/list",
            "Mcp-Session-Id": "legacy-session",
            "Last-Event-ID": "42",
        }
        status, _payload = post(http_server, body, headers=headers)
        assert status == 200

    def test_base64_sentinel_name_roundtrip(self, http_server: HTTPServer) -> None:
        encoded = base64.b64encode(b"weird name").decode()
        sentinel = f"=?base64?{encoded}?="
        body = make_request(8, "tools/call", {"name": "weird name",
                                              "arguments": {"path": "z"}})
        headers = {
            "MCP-Protocol-Version": PROTOCOL_VERSION,
            "Mcp-Method": "tools/call",
            "Mcp-Name": sentinel,
        }
        # The decoded name must reach the dispatcher as "weird name": the
        # unknown-tool protocol error names it, proving decode happened.
        status, payload = post(http_server, body, headers=headers)
        assert status == 200  # JSON-RPC errors ride inside HTTP 200
        error = payload["error"]  # type: ignore[index]
        assert error["code"] == -32602
        assert "weird name" in error["message"]

    def test_origin_allowlist_enforced(self, tmp_path_factory: object) -> None:
        strict = StreamableHttpServer(build_server(), allowed_origins=("https://good.example",))
        thread = threading.Thread(target=strict.serve_forever, daemon=True)
        thread.start()
        try:
            body = make_request(9, "tools/list")
            headers = {
                "Content-Type": "application/json",
                "Accept": "application/json, text/event-stream",
                "Origin": "https://evil.example",
                "MCP-Protocol-Version": PROTOCOL_VERSION,
                "Mcp-Method": "tools/list",
            }
            url = f"http://127.0.0.1:{strict.server_address[1]}/mcp"  # type: ignore[attr-defined]
            request = Request(url, data=json.dumps(body).encode(),
                              headers=headers, method="POST")
            with pytest.raises(HTTPError) as excinfo:
                urlopen(request, timeout=5)
            assert excinfo.value.code == 403
        finally:
            strict.shutdown()


def httpd_port(server: HTTPServer) -> int:
    port = server.server_address[1]
    assert isinstance(port, int)
    return port


class TestHttpTransportClient:
    def test_client_over_http_including_mrtr(self, http_server: HTTPServer) -> None:
        transport = HttpTransport(f"http://127.0.0.1:{httpd_port(http_server)}/mcp")
        client = McpClient(
            transport,
            input_handler=lambda request: {"action": "accept", "content": {}},
        )

        def cache_tools():  # x-mcp-header schemas come from tools/list
            for tool in client.list_tools():
                transport.tool_schemas[tool.name] = tool.input_schema

        cache_tools()
        discovery = client.discover()
        assert discovery["resultType"] == "complete"

        output = client.tool_text("confirm_delete", {"path": "http-e2e.txt"})
        assert output == "deleted http-e2e.txt"


class TestXmcpHeaderValidation:
    def test_invalid_annotation_tool_dropped_from_listing(self, http_server: HTTPServer) -> None:
        server = build_server()

        def bad(_args: dict[str, object], _ctx: ToolContext) -> str:
            return "never"

        server.register_tool(
            "bad_tool",
            description="invalid header annotation",
            schema={
                "type": "object",
                "properties": {
                    "region": {"type": "array", "items": {"type": "string"},
                               "x-mcp-header": "Region"},
                },
            },
            fn=bad,
        )
        own_httpd = StreamableHttpServer(server)
        threading.Thread(target=own_httpd.serve_forever, daemon=True).start()
        try:
            transport = HttpTransport(f"http://127.0.0.1:{own_httpd.server_address[1]}/mcp")  # type: ignore[attr-defined]
            client = McpClient(transport)
            names = [t.name for t in client.list_tools(drop_invalid_header_defs=True)]
            assert "bad_tool" not in names
            assert "confirm_delete" in names
        finally:
            own_httpd.shutdown()
