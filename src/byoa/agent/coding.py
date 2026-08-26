"""Chapter 04 flagship: a small terminal coding agent.

This module *assembles* the pieces built in earlier chapters — workspace
filesystem tools, an allow-listed shell, a task list, and the agent loop —
into a coherent coding-agent implementation with safe defaults.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from byoa.agent import AgentLoop, AgentResult
from byoa.context import ContextManager, Summarizer
from byoa.llm import LLM
from byoa.tools import ShellPolicy, ToolRegistry, Workspace, file_tools, shell_tool, todo_tools
from byoa.tools.todo import TodoStore

DEFAULT_SYSTEM_PROMPT = """\
You are a careful coding agent working inside a project directory.

Working rules:
1. Understand before changing: list and read relevant files first.
2. Make the smallest change that satisfies the task.
3. Verify your work by running allowed commands (tests) when possible.
4. Keep the user's task list (todo_write/todo_read) up to date for multi-step work.
5. When the task is done, reply with a short summary of what changed.

Safety rules:
- Stay inside the workspace. Paths outside it are blocked.
- Only allow-listed shell commands run; anything else is denied.
- Never invent file contents; read files before editing them.
"""


@dataclass
class CodingAgentConfig:
    workspace_root: Path
    allowed_commands: tuple[str, ...] = ("pytest*", "python -m pytest*", "python *", "ls", "ls *")
    max_turns: int = 30
    max_context_tokens: int = 100_000
    system_prompt: str = DEFAULT_SYSTEM_PROMPT


@dataclass
class CodingAgent:
    """Wires tools + loop into one ready-to-run coding agent."""

    llm: LLM
    config: CodingAgentConfig
    on_event: Callable[[object], None] | None = None
    summarizer: Summarizer | None = None
    # populated at construction:
    workspace: Workspace = field(init=False)
    registry: ToolRegistry = field(init=False)
    todos: TodoStore = field(init=False)
    loop: AgentLoop = field(init=False)
    shell_policy: ShellPolicy = field(init=False)

    def __post_init__(self) -> None:
        self.workspace = Workspace(self.config.workspace_root)
        self.todos = TodoStore()
        self.shell_policy = ShellPolicy(
            allowed_patterns=self.config.allowed_commands,
            extra_env={"PYTHONPATH": str(self.config.workspace_root.resolve())},
        )
        self.registry = self._build_registry()
        context_manager: ContextManager | None = None
        if self.config.max_context_tokens > 0:
            context_manager = ContextManager(
                max_context_tokens=self.config.max_context_tokens,
                summarizer=self.summarizer,
            )
        self.loop = AgentLoop(
            self.llm,
            self.registry,
            system_prompt=self.config.system_prompt,
            max_turns=self.config.max_turns,
            context_manager=context_manager,
            on_event=self.on_event,
        )

    def _build_registry(self) -> ToolRegistry:
        from byoa.tools.fs import (
            repo_summary_tool,
            symbol_search_tool,
            vcs_snapshot_tool,
        )

        registry = ToolRegistry()
        registry.register_all(file_tools(self.workspace))
        registry.register(symbol_search_tool(self.workspace))
        registry.register(repo_summary_tool(self.workspace))
        registry.register(vcs_snapshot_tool(self.workspace))
        registry.register(shell_tool(self.shell_policy, cwd=str(self.workspace.root)))
        registry.register_all(todo_tools(self.todos))
        return registry

    def run(self, task: str) -> AgentResult:
        return self.loop.run(task)

    def registry_for_tests(self) -> ToolRegistry:
        """Expose the underlying registry so tests can swap a gated one in."""
        registry = ToolRegistry()
        registry._tools = dict(self.registry._tools)  # noqa: SLF001 - test seam
        return registry


__all__ = ["CodingAgent", "CodingAgentConfig"]
