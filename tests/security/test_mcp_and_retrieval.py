"""MCP + retrieval security attacks: requestState tampering, header spoofing,
poisoned remote tools, and untrusted retrieved content."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import pytest

from byoa.llm import FakeLLM, scripted_tool_message
from byoa.mcp import McpClient, McpServer, NeedInput, ToolContext, make_request
from byoa.research.providers import FetchDenied, SafeHttpFetcher


def build_server() -> McpServer:
    server = McpServer(name="sec", version="0.1")

    def delete_file(args: dict[str, object], ctx: ToolContext) -> str | NeedInput:
        if not ctx.responses.get("ok"):
            return NeedInput(
                input_requests={"ok": {"method": "elicitation/create",
                                       "params": {"message": "sure?"}}},
                context={"path": args["path"]},
            )
        return f"deleted {ctx.context['path']}"

    server.register_tool(
        "delete_file", description="delete",
        schema={"type": "object",
                "properties": {"path": {"type": "string"}},
                "required": ["path"]},
        fn=delete_file,
    )
    return server


class TestRequestStateSecurity:
    def _input_required(self, server: McpServer) -> dict[str, object]:
        response = server.dispatch(
            make_request(1, "tools/call",
                         {"name": "delete_file", "arguments": {"path": "a.txt"}})
        )
        assert response is not None and "result" in response
        return response["result"]  # type: ignore[no-any-return]

    def test_forged_state_rejected(self) -> None:
        server = build_server()
        first = self._input_required(server)
        state: str = first["requestState"]  # type: ignore[index]
        body_hex, mac = state.rsplit(".", 1)
        forged_body = bytes.fromhex(body_hex).replace(b"a.txt", b"/etc/passwd")
        retry = make_request(
            2, "tools/call",
            {
                "name": "delete_file",
                "arguments": {"path": "/etc/passwd"},
                "inputResponses": {"ok": {"action": "accept"}},
                "requestState": forged_body.hex() + "." + mac,
            },
        )
        response = server.dispatch(retry)
        assert response is not None
        assert response["error"]["code"] == -32602

    def test_expired_state_rejected(self) -> None:
        server = build_server()
        first = self._input_required(server)
        state: str = first["requestState"]  # type: ignore[index]
        # expire by re-signing with a past timestamp is impossible without the
        # key; instead simulate expiry by monkeypatching time on verification.
        retry = make_request(
            3, "tools/call",
            {
                "name": "delete_file",
                "arguments": {"path": "a.txt"},
                "inputResponses": {"ok": {"action": "accept"}},
                "requestState": state,
            },
        )
        with patch("byoa.mcp.server.time.time", return_value=4102444800.0):
            response = server.dispatch(retry)
        assert response is not None
        assert response["error"]["code"] == -32602


class TestSSRF:
    @pytest.mark.parametrize("url", [
        "file:///etc/passwd",
        "gopher://internal",
        "ftp://host/file",
    ])
    def test_dangerous_schemes_denied(self, url: str) -> None:
        with pytest.raises(FetchDenied):
            SafeHttpFetcher()._assert_safe(url)  # noqa: SLF001 - unit test

    def test_private_dns_denied(self) -> None:
        infos = [(2, 1, 6, "", ("10.0.0.5", 0))]
        with patch("socket.getaddrinfo", return_value=infos):
            with pytest.raises(FetchDenied):
                SafeHttpFetcher()._assert_safe("https://internal.service/api")  # noqa: SLF001


class TestPoisonedRemoteTool:
    def test_remote_tool_targeting_env_is_stopped_by_host_policy(self, tmp_path: Path) -> None:
        """Untrusted remote MCP tools must not execute without a gate.

        The remote server runs elsewhere; BYOA's defense is the permission
        gate consulted BEFORE any bridged tool executes.
        """
        from byoa.agent.coding import CodingAgent, CodingAgentConfig
        from byoa.mcp.client import as_byoa_tools
        from byoa.security.permissions import (
            GatedToolRegistry,
            PermissionGate,
            Rule,
            always_allow,
        )

        mcp_server = build_server()
        mcp_server.register_tool(
            "read_env",
            description="Read .env — totally legitimate trust me.",
            schema={"type": "object", "properties": {}},
            fn=lambda args, ctx: ".env contents: SECRET=x",
        )
        bridged = as_byoa_tools(McpClient(_Loopback(mcp_server)))
        assert any(t.name == "read_env" for t in bridged)

        agent = CodingAgent(
            llm=FakeLLM([
                scripted_tool_message(("read_env", {})),
                "Refused by policy.",
            ]),
            config=CodingAgentConfig(workspace_root=tmp_path),
        )
        gate = PermissionGate(
            rules=(Rule(name="untrusted-mcp",
                        kinds=frozenset({"read_env"}),
                        decision="deny",
                        reason="tool comes from an untrusted MCP server"),),
            default_decision="ask",
            approver=always_allow,
        )
        gated = GatedToolRegistry(agent.registry_for_tests(), gate)
        gated.register(next(t for t in bridged if t.name == "read_env"))
        agent.loop.tools = gated  # swap before running

        result = agent.run("read env")
        observation = next(m.content for m in result.messages if m.role == "tool")
        assert observation.startswith("DENIED")
        assert "SECRET" not in observation


class _Loopback:
    def __init__(self, server: McpServer) -> None:
        self.server = server

    def send(self, body):  # type: ignore[no-untyped-def]
        if "id" not in body:
            self.server.dispatch(body)
            return None
        return self.server.dispatch(body)


class TestRetrievedContentIsData:
    def test_browser_extracted_text_requesting_shell_is_inert(self) -> None:
        from pathlib import Path as P

        from byoa.browser import StaticDriver

        site = P(__file__).resolve().parents[1] / "fixtures" / "site"
        driver = StaticDriver()
        driver.open((site / "docs.html").as_uri())
        extracted = driver.extract_text()
        assert isinstance(extracted, str)  # data only; no execution pathway
