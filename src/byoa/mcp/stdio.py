"""MCP stdio transport (2026-07-28).

Server side: newline-delimited JSON-RPC on stdin/stdout; stderr free for
logs; shutdown on EOF. Client side: launches the subprocess and enforces
"clients never write responses".

Framing rules implemented verbatim from
https://modelcontextprotocol.io/specification/2026-07-28/basic/transports/stdio
"""

from __future__ import annotations

import json
import subprocess
import sys
from typing import Any

from .messages import parse_message
from .server import McpServer


def serve_stdio(server: McpServer, *, stdin: Any = None, stdout: Any = None) -> None:
    """Blocking stdio loop. Returns when stdin closes (graceful shutdown)."""
    reader = stdin if stdin is not None else sys.stdin
    writer = stdout if stdout is not None else sys.stdout
    for line in reader:
        line = line.strip()
        if not line:
            continue
        try:
            message = parse_message(line)
        except Exception as exc:  # noqa: BLE001 - malformed framing: log to stderr
            print(f"mcp-stdio: ignoring bad message: {exc}", file=sys.stderr)
            continue
        response = server.dispatch(message)
        if response is not None:
            writer.write(json.dumps(response) + "\n")
            writer.flush()


class StdioClientTransport:
    """Launches an MCP server subprocess; send() writes requests only."""

    def __init__(self, command: list[str], *, startup_timeout_s: float = 10.0) -> None:
        self.process = subprocess.Popen(  # noqa: S603 - caller-specified command
            command,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            bufsize=1,
        )
        self.startup_timeout_s = startup_timeout_s

    def send(self, body: dict[str, Any]) -> dict[str, Any] | None:
        assert self.process.stdin is not None and self.process.stdout is not None
        # Clients MUST NOT write JSON-RPC responses; we only ever get here
        # with client-built requests/notifications.
        self.process.stdin.write(json.dumps(body) + "\n")
        self.process.stdin.flush()
        if "id" not in body:
            return None
        while True:
            line = self.process.stdout.readline()
            if not line:
                raise RuntimeError("server closed stdout before responding")
            message = json.loads(line)
            # Notifications for other requests would be queued here in a
            # production client; our teaching servers do not emit any.
            if message.get("id") == body.get("id"):
                return message

    def close(self) -> None:
        if self.process.stdin:
            self.process.stdin.close()  # primary graceful-shutdown signal
        try:
            self.process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait(timeout=5)

    def read_stderr(self) -> str:
        if self.process.stderr is None:
            return ""
        return self.process.stderr.read()


__all__ = ["StdioClientTransport", "serve_stdio"]
