"""Shell execution tool guarded by an explicit allow-list policy.

Design rules:

1. Nothing runs unless it matches a pattern the *human* configured.
2. Child processes get a minimal environment: no API keys leak into commands.
3. Output and runtime are capped so a runaway command cannot eat the machine.
"""

from __future__ import annotations

import fnmatch
import os
import subprocess
from dataclasses import dataclass, field
from typing import Any

from .base import Tool

_SAFE_ENV_KEYS = ("PATH", "HOME", "LANG", "LC_ALL", "TMPDIR", "SYSTEMROOT", "COMSPEC")
DEFAULT_TIMEOUT_S = 30
DEFAULT_MAX_OUTPUT_CHARS = 8_000


@dataclass(frozen=True)
class ShellPolicy:
    """What the agent may run, for how long, and how much output it sees."""

    allowed_patterns: tuple[str, ...] = ()
    timeout_s: int = DEFAULT_TIMEOUT_S
    max_output_chars: int = DEFAULT_MAX_OUTPUT_CHARS
    extra_env: dict[str, str] = field(default_factory=dict)

    def allows(self, command: str) -> bool:
        return any(fnmatch.fnmatch(command.strip(), pattern) for pattern in self.allowed_patterns)

    def child_env(self) -> dict[str, str]:
        env = {key: os.environ[key] for key in _SAFE_ENV_KEYS if key in os.environ}
        env.update(self.extra_env)
        return env


def shell_tool(policy: ShellPolicy, *, cwd: str | None = None) -> Tool:
    def run(args: dict[str, Any]) -> str:
        command: str = args["command"].strip()
        if not policy.allows(command):
            return (
                f"DENIED: command {command!r} is not in the allow-list. "
                f"Allowed patterns: {list(policy.allowed_patterns)}. "
                "Ask the user to extend the policy if this command is required."
            )
        timeout_s = int(args.get("timeout_s", policy.timeout_s))
        timeout_s = min(timeout_s, policy.timeout_s)
        try:
            completed = subprocess.run(
                command,
                shell=True,
                cwd=cwd,
                capture_output=True,
                text=True,
                timeout=timeout_s,
                env=policy.child_env(),
            )
        except subprocess.TimeoutExpired:
            return f"ERROR: command timed out after {timeout_s}s and was killed."
        output = _format_output(completed.stdout, completed.stderr, policy.max_output_chars)
        return f"exit_code={completed.returncode}\n{output}"

    return Tool(
        name="run_command",
        description=(
            "Run a shell command inside the project. Only allow-listed commands "
            "execute; others are denied. Returns exit code plus stdout/stderr."
        ),
        parameters={
            "type": "object",
            "properties": {
                "command": {"type": "string"},
                "timeout_s": {
                    "type": "integer",
                    "description": "Per-call cap in seconds, bounded by policy",
                },
            },
            "required": ["command"],
            "additionalProperties": False,
        },
        func=run,
    )


def _format_output(stdout: str, stderr: str, limit: int) -> str:
    parts = []
    if stdout:
        parts.append(f"stdout:\n{stdout.strip()}")
    if stderr:
        parts.append(f"stderr:\n{stderr.strip()}")
    rendered = "\n".join(parts) or "(no output)"
    if len(rendered) > limit:
        keep_head = limit * 2 // 3
        keep_tail = limit // 3
        rendered = (
            rendered[:keep_head]
            + f"\n... [output truncated, {len(rendered) - limit} characters removed] ...\n"
            + rendered[-keep_tail:]
        )
    return rendered


__all__ = ["ShellPolicy", "shell_tool"]
