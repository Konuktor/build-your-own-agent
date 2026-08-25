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
    """What the agent may run, for how long, and how much output it sees.

    Security notes (honest boundaries):

    - Pattern matching is on the command string. With ``reject_metacharacters``
      enabled (default) shell operators outside quotes are refused, closing
      the classic ``pytest; rm -rf /`` bypass.
    - An allow-list is NOT a sandbox. Quoted content, interpreters, and
      legitimate tools can still do damage inside their own scope. See
      docs/architecture/security.md and Chapter 17 for real isolation.
    """

    allowed_patterns: tuple[str, ...] = ()
    timeout_s: int = DEFAULT_TIMEOUT_S
    max_output_chars: int = DEFAULT_MAX_OUTPUT_CHARS
    extra_env: dict[str, str] = field(default_factory=dict)
    reject_metacharacters: bool = True

    def allows(self, command: str) -> tuple[bool, str]:
        """Return (allowed, reason). Reason explains refusals."""
        stripped = command.strip()
        if self.reject_metacharacters:
            offending = _unquoted_metacharacters(stripped)
            if offending:
                return (
                    False,
                    f"shell metacharacter(s) {offending!r} outside quotes are "
                    "rejected by policy (injection guard)",
                )
        if any(fnmatch.fnmatch(stripped, pattern) for pattern in self.allowed_patterns):
            return True, ""
        return False, "command does not match any allowed pattern"

    def child_env(self) -> dict[str, str]:
        env = {key: os.environ[key] for key in _SAFE_ENV_KEYS if key in os.environ}
        env.update(self.extra_env)
        return env


_METACHARS = set(";|&`$><\n\\")


def _unquoted_metacharacters(command: str) -> str:
    """Metacharacters appearing outside single/double quotes."""
    found: list[str] = []
    quote: str | None = None
    for char in command:
        if quote:
            if char == quote:
                quote = None
            continue
        if char in ("'", '"'):
            quote = char
        elif char in _METACHARS:
            if char not in found:
                found.append(char)
    return "".join(found)


def shell_tool(policy: ShellPolicy, *, cwd: str | None = None) -> Tool:
    def run(args: dict[str, Any]) -> str:
        command: str = args["command"].strip()
        allowed, reason = policy.allows(command)
        if not allowed:
            return (
                f"DENIED: command {command!r}: {reason}. "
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
