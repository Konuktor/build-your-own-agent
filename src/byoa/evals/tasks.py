"""Deterministic example tasks demonstrating what the eval harness measures.

Every task runs offline with FakeLLM. The scripts encode *competent* agent
behavior; the checks verify the workspace end-state, so if the loop, tools,
or context logic regress, these tasks fail.
"""

from __future__ import annotations

from pathlib import Path

from byoa.agent import AgentResult
from byoa.evals.base import TaskSpec
from byoa.llm import scripted_tool_message
from byoa.tools import ToolRegistry, Workspace, file_tools


def _fs_tools(root: Path) -> ToolRegistry:
    registry = ToolRegistry()
    registry.register_all(file_tools(Workspace(root)))
    return registry


def read_file_and_answer() -> TaskSpec:
    def setup(root: Path) -> None:
        (root / "answer.txt").write_text("The capital of Wakanda is Birnin Zana.\n")

    def check(root: Path, result: object) -> bool:
        return "Birnin Zana" in getattr(result, "output", "")

    return TaskSpec(
        name="read-file-and-answer",
        prompt="What is the capital of Wakanda? Read answer.txt.",
        script=[
            scripted_tool_message(("read_file", {"path": "answer.txt"})),
            "The capital of Wakanda is Birnin Zana.",
        ],
        setup=setup,
        tools=_fs_tools,
        check=check,
    )


def locate_symbol() -> TaskSpec:
    def setup(root: Path) -> None:
        (root / "app.py").write_text("def deploy_service():\n    pass\n")

    def check(root: Path, result: object) -> bool:
        return "deploy_service" in getattr(result, "output", "")

    return TaskSpec(
        name="locate-symbol",
        prompt="Which function is defined in app.py?",
        script=[
            scripted_tool_message(("grep_search", {"pattern": r"^def ", "glob": "*.py"})),
            "The function defined in app.py is deploy_service.",
        ],
        setup=setup,
        tools=_fs_tools,
        check=check,
    )


def modify_one_file_correctly() -> TaskSpec:
    def setup(root: Path) -> None:
        (root / "config.ini").write_text("mode = dev\nretries = 3\n")

    def check(root: Path, result: object) -> bool:
        text = (root / "config.ini").read_text()
        return "retries = 5" in text and "retries = 3" not in text

    return TaskSpec(
        name="modify-one-file",
        prompt="Set retries to 5 in config.ini.",
        script=[
            scripted_tool_message(("read_file", {"path": "config.ini"})),
            scripted_tool_message(
                (
                    "apply_edit",
                    {
                        "path": "config.ini",
                        "old_string": "retries = 3",
                        "new_string": "retries = 5",
                    },
                )
            ),
            "Done. retries is now 5.",
        ],
        setup=setup,
        tools=_fs_tools,
        check=check,
    )


def recover_from_tool_error() -> TaskSpec:
    """The model first calls an unknown tool, then corrects itself."""

    def setup(root: Path) -> None:
        (root / "note.txt").write_text("ok\n")

    def check(root: Path, result: AgentResult) -> bool:
        return result.stop_reason == "completed" and "recovered" in result.output.lower()

    return TaskSpec(
        name="recover-from-tool-error",
        prompt="Read note.txt using whatever tool works.",
        script=[
            scripted_tool_message(("cat_file", {"path": "note.txt"})),  # unknown tool
            scripted_tool_message(("read_file", {"path": "note.txt"})),
            "Recovered with read_file: note.txt says ok.",
        ],
        setup=setup,
        tools=_fs_tools,
        check=check,
    )


def run_test_and_report() -> TaskSpec:
    import sys

    python = sys.executable

    def setup(root: Path) -> None:
        (root / "value.txt").write_text("7\n")

    def tools(root: Path) -> ToolRegistry:
        registry = ToolRegistry()
        registry.register_all(file_tools(Workspace(root)))
        from byoa.tools import ShellPolicy, shell_tool

        registry.register(shell_tool(ShellPolicy(allowed_patterns=("*",))))
        return registry

    def check(root: Path, result: object) -> bool:
        return "PASS" in getattr(result, "output", "")

    probe = f'"{python}" -c "assert open(\'value.txt\').read().strip()==\'7\'"'
    return TaskSpec(
        name="run-test-and-report",
        prompt="Verify value.txt contains 7 by running a command, then say PASS or FAIL.",
        script=[
            scripted_tool_message(("run_command", {"command": probe})),
            "Verification command exited 0. PASS",
        ],
        setup=setup,
        tools=tools,
        check=check,
    )


def all_tasks() -> list[TaskSpec]:
    return [
        read_file_and_answer(),
        locate_symbol(),
        modify_one_file_correctly(),
        recover_from_tool_error(),
        run_test_and_report(),
    ]
