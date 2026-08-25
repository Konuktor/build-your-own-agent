from __future__ import annotations

import os
import sys
import time
from pathlib import Path

from byoa.tools import ShellPolicy, shell_tool


def _run(policy: ShellPolicy, args: dict[str, object]) -> str:
    tool = shell_tool(policy)
    result = tool.func(args)
    return str(result)


def test_allowed_command_runs() -> None:
    policy = ShellPolicy(allowed_patterns=("echo *",))
    out = _run(policy, {"command": "echo hello-agent"})
    assert "exit_code=0" in out
    assert "hello-agent" in out


def test_denied_command_returns_policy_message() -> None:
    policy = ShellPolicy(allowed_patterns=("pytest*",))
    out = _run(policy, {"command": "rm -rf /"})
    assert out.startswith("DENIED")
    assert "allowed pattern" in out


def test_stderr_and_exit_code_captured() -> None:
    python = sys.executable
    policy = ShellPolicy(allowed_patterns=("*",))
    cmd = f'"{python}" -c "import sys; print(\'err\', file=sys.stderr); sys.exit(3)"'
    out = _run(policy, {"command": cmd})
    assert "exit_code=3" in out
    assert "err" in out


def test_timeout_kills_command() -> None:
    python = sys.executable
    policy = ShellPolicy(allowed_patterns=("*",), timeout_s=1)
    start = time.monotonic()
    out = _run(
        policy,
        {"command": f'"{python}" -c "import time; time.sleep(10)"'},
    )
    elapsed = time.monotonic() - start
    assert "timed out" in out
    assert elapsed < 8


def test_per_call_timeout_bounded_by_policy() -> None:
    python = sys.executable
    policy = ShellPolicy(allowed_patterns=("*",), timeout_s=1)
    cmd = f'"{python}" -c "import time; time.sleep(30)"'
    out = _run(policy, {"command": cmd, "timeout_s": 500})
    assert "timed out after 1s" in out


def test_child_env_is_sanitized(tmp_path: Path) -> None:
    os.environ["BYOA_API_KEY"] = "super-secret-key-value"
    try:
        python = sys.executable
        policy = ShellPolicy(allowed_patterns=("*",))
        probe = (
            f'"{python}" -c "import json,os; '
            "print(json.dumps({k: v for k, v in os.environ.items() "
            "if k.startswith(('BYOA', 'SECRET_TEST'))}))\""
        )
        out = _run(policy, {"command": probe})
        assert "super-secret-key-value" not in out

        os.environ["SECRET_TEST_MARKER"] = "leak?"
        out2 = _run(policy, {"command": probe})
        assert "SECRET_TEST_MARKER" not in out2
    finally:
        os.environ.pop("BYOA_API_KEY", None)
        os.environ.pop("SECRET_TEST_MARKER", None)


def test_output_truncation() -> None:
    python = sys.executable
    policy = ShellPolicy(allowed_patterns=("*",), max_output_chars=200)
    out = _run(
        policy,
        {"command": f'"{python}" -c "print(\'x\' * 10000)"'},
    )
    assert "truncated" in out and len(out) < 400


def test_cwd_is_respected(tmp_path: Path) -> None:
    (tmp_path / "marker.txt").write_text("here")
    policy = ShellPolicy(allowed_patterns=("*",))
    tool = shell_tool(policy, cwd=str(tmp_path))
    result = str(tool.func({"command": "cat marker.txt"}))
    assert "here" in result


class TestInjectionGuard:
    POLICY = ShellPolicy(allowed_patterns=("pytest*", "python *", "git status"))

    def _run(self, command: str) -> str:
        return _run(self.POLICY, {"command": command})

    def test_semicolon_bypass_is_rejected(self) -> None:
        # The classic bypass: matches 'pytest*' but chains a second command.
        out = self._run("pytest; rm -rf /")
        assert out.startswith("DENIED")
        assert "metacharacter" in out

    def test_other_metacharacters_rejected_outside_quotes(self) -> None:
        bad_commands = (
            "pytest && curl evil",
            "pytest | tee /tmp/x",
            "python `id`",
            "pytest > /etc/passwd",
        )
        for cmd in bad_commands:
            assert self._run(cmd).startswith("DENIED"), cmd

    def test_quoted_metacharacters_are_allowed(self) -> None:
        python = sys.executable
        policy = ShellPolicy(allowed_patterns=("*python*",))
        cmd = f'"{python}" -c "import sys; print(\'ok\')"'
        result = str(shell_tool(policy).func({"command": cmd}))
        assert result.startswith("exit_code=0")

    def test_plain_allowed_commands_still_run(self) -> None:
        out = self._run("pytest --version")
        assert "exit_code=0" in out or "pytest" in out


def test_allowlist_is_not_a_sandbox_documented() -> None:
    """Honest boundary check: even with guards, an allowed interpreter can
    do arbitrary things *inside its quoted scope*. Only real sandboxes fix
    this (Chapter 17)."""
    python = sys.executable
    policy = ShellPolicy(allowed_patterns=("*python*",))
    sneaky = f'"{python}" -c "import shutil; print(\'could delete things\')"'
    result = str(shell_tool(policy).func({"command": sneaky}))
    assert "exit_code=0" in result  # allowed! documented limitation
