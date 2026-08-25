"""Deterministic coding-agent tasks on controlled fixture repositories.

Each task: setup copies a fixture project into a temp workspace, FakeLLM
performs the competent edit sequence, and the checker asserts the END STATE
(files, tests passing). These are the coding equivalents of unit evals —
they catch regressions in tools/loop wiring, not model intelligence.
"""

from __future__ import annotations

import shutil
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from byoa.agent.coding import CodingAgent, CodingAgentConfig
from byoa.evals.base import EvalReport, TaskResult
from byoa.llm import FakeLLM, ScriptItem, scripted_tool_message

FIXTURES = Path(__file__).resolve().parents[3] / "tests" / "fixtures" / "projects"
PYTHON = sys.executable


@dataclass
class CodingTask:
    name: str
    fixture: str  # subdirectory of tests/fixtures/projects
    script_factory: Callable[[Path], list[ScriptItem]]
    check: Callable[[Path], bool]
    verify_command: str


FIX_ADD = {
    "old_string": "return a - b",
    "new_string": "return a + b",
    "path": "calc.py",
}
FIX_RETRIES = {
    "old_string": "retries = 0",
    "new_string": "retries = 3",
    "path": "settings.ini",
}
RENAME_CLASS = {
    "old_string": "class UserAccount",
    "new_string": "class Member",
    "path": "models.py",
}
RENAME_IMPORT = {
    "old_string": "from models import UserAccount",
    "new_string": "from models import Member",
    "path": "service.py",
}
RENAME_CALL = {
    "old_string": "return UserAccount()",
    "new_string": "return Member()",
    "path": "service.py",
}
RENAME_TEST = {"old_string": '"UserAccount"', "new_string": '"Member"', "path": "test_service.py"}


def _copy_fixture(name: str, root: Path) -> None:
    shutil.copytree(FIXTURES / name, root, dirs_exist_ok=True)


def make_agent(workspace: Path, script: list[ScriptItem]) -> CodingAgent:
    return CodingAgent(
        llm=FakeLLM(script),
        config=CodingAgentConfig(
            workspace_root=workspace,
            allowed_commands=("*",),
            max_context_tokens=0,  # tiny scripted runs don't need compaction
        ),
    )


# ------------------------------------------------------------------ tasks


def simple_bug_fix() -> CodingTask:
    def script(root: Path) -> list[ScriptItem]:
        _ = root
        fix = f'"{PYTHON}" -c "from calc import add; assert add(2,3)==5"'
        return [
            scripted_tool_message(("read_file", {"path": "calc.py"})),
            scripted_tool_message(("apply_edit", FIX_ADD)),
            scripted_tool_message(("run_command", {"command": fix})),
            "Fixed the operator and verified add(2,3)==5.",
        ]

    def check(root: Path) -> bool:
        text = (root / "calc.py").read_text()
        return "return a + b" in text

    return CodingTask("bug-fix-operator", "bugfix", script, check, "python -c '...'")


def configuration_bug() -> CodingTask:
    def script(root: Path) -> list[ScriptItem]:
        probe = f'"{PYTHON}" -c "import app; assert app.retry_count() > 0"'
        return [
            scripted_tool_message(("read_file", {"path": "settings.ini"})),
            scripted_tool_message(("vcs_snapshot", {})),  # soft-fails (no git): recovery demo
            scripted_tool_message(("apply_edit", FIX_RETRIES)),
            scripted_tool_message(("run_command", {"command": probe})),
            "Raised retries to 3; probe passes.",
        ]

    def check(root: Path) -> bool:
        return "retries = 3" in (root / "settings.ini").read_text()

    return CodingTask("config-bug-retries", "config-bug", script, check, "python -c probe")


def cross_file_rename() -> CodingTask:
    def script(root: Path) -> list[ScriptItem]:
        member_assert = "from service import create; assert type(create()).__name__=='Member'"
        probe = f'"{PYTHON}" -c "{member_assert}"'
        return [
            scripted_tool_message(("symbol_search", {"query": "UserAccount"})),
            scripted_tool_message(("apply_edit", RENAME_CLASS)),
            scripted_tool_message(("apply_edit", RENAME_IMPORT)),
            scripted_tool_message(("apply_edit", RENAME_CALL)),
            scripted_tool_message(("apply_edit", RENAME_TEST)),
            scripted_tool_message(("run_command", {"command": probe})),
            "Renamed UserAccount to Member across all three files.",
        ]

    def check(root: Path) -> bool:
        joined = (
            (root / "models.py").read_text()
            + (root / "service.py").read_text()
            + (root / "test_service.py").read_text()
        )
        return "Member" in joined and "UserAccount" not in joined

    return CodingTask("cross-file-rename", "refactor", script, check, "python -c probe")


def all_coding_tasks() -> list[CodingTask]:
    return [simple_bug_fix(), configuration_bug(), cross_file_rename()]


def run_coding_task(task: CodingTask) -> TaskResult:
    """Bridge CodingTask into the generic eval harness."""
    import tempfile

    with tempfile.TemporaryDirectory(prefix="byoa-coding-eval-") as tmp:
        workspace = Path(tmp) / "project"
        _copy_fixture(task.fixture, workspace)

        agent = make_agent(workspace, task.script_factory(workspace))
        result = agent.run(f"Fix the {task.name} issue.")
        ok = False
        detail = ""
        try:
            ok = task.check(workspace)
        except Exception as exc:  # noqa: BLE001
            detail = f"checker raised: {exc}"

        from byoa.agent.trace import Trace

        return TaskResult(
            task_name=task.name,
            success=ok,
            turns=result.turns,
            tool_errors=result.trace.tool_errors() if isinstance(result.trace, Trace) else 0,
            stop_reason=result.stop_reason,
            detail=detail or result.output[:160],
        )


def run_coding_suite(tasks: list[CodingTask] | None = None) -> EvalReport:


    report = EvalReport()
    for task in tasks if tasks is not None else all_coding_tasks():
        report.rows.append(run_coding_task(task))
    return report
