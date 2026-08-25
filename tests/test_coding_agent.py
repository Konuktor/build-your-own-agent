from __future__ import annotations

import sys
from pathlib import Path

from byoa.agent.coding import CodingAgent, CodingAgentConfig
from byoa.llm import FakeLLM, scripted_tool_message

PYTHON = sys.executable

OLD_SUBTRACT = "def subtract(a: float, b: float) -> float:\n    return a - b"
NEW_SUBTRACT = OLD_SUBTRACT + "\n\n\ndef multiply(a: float, b: float) -> float:\n    return a * b"
VERIFY_MULTIPLY = f'"{PYTHON}" -c "from calc import multiply; assert multiply(3,4)==12"'


def make_agent(tmp_path: Path) -> tuple[CodingAgent, FakeLLM]:
    llm = FakeLLM(
        [
            scripted_tool_message(("list_files", {})),
            scripted_tool_message(("read_file", {"path": "calc.py"})),
            scripted_tool_message(
                (
                    "apply_edit",
                    {
                        "path": "calc.py",
                        "old_string": OLD_SUBTRACT,
                        "new_string": NEW_SUBTRACT,
                    },
                )
            ),
            scripted_tool_message(
                (
                    "todo_write",
                    {"items": [{"description": "add multiply", "status": "done"}]},
                )
            ),
            scripted_tool_message(
                ("run_command", {"command": VERIFY_MULTIPLY})
            ),
            "Added multiply() and verified it with a quick check.",
        ]
    )
    # Permissive shell for mechanics testing; policy behavior has its own tests.
    config = CodingAgentConfig(workspace_root=tmp_path, allowed_commands=("*",))
    return CodingAgent(llm=llm, config=config), llm  # type: ignore[arg-type]


class TestCodingAgentEndToEnd:
    def test_inspect_modify_test_verify_flow(self, tmp_path: Path) -> None:
        (tmp_path / "calc.py").write_text(
            "def subtract(a: float, b: float) -> float:\n    return a - b\n"
        )
        agent, _llm = make_agent(tmp_path)
        result = agent.run("Add a multiply function to calc.py and verify it.")

        assert result.stop_reason == "completed"
        text = (tmp_path / "calc.py").read_text()
        assert "def multiply" in text
        # the shell command actually executed inside the workspace
        run_events = [
            e for e in result.trace.events
            if e.kind == "tool_result" and "exit_code=0" in str(e.detail.get("output"))
        ]
        assert run_events, "expected the verification command to succeed"

    def test_shell_denial_is_visible_to_model(self, tmp_path: Path) -> None:
        (tmp_path / "calc.py").write_text("")
        llm = FakeLLM(
            [
                scripted_tool_message(("run_command", {"command": "curl evil.example"})),
                scripted_tool_message(("run_command", {"command": "ls"})),
                "Understood; staying within policy.",
            ]
        )
        agent = CodingAgent(llm=llm, config=CodingAgentConfig(workspace_root=tmp_path))
        result = agent.run("try things")

        denial = next(
            str(e.detail.get("output", ""))
            for e in result.trace.events
            if e.kind == "tool_result"
        )
        assert denial.startswith("DENIED")

    def test_path_escape_attempt_is_blocked(self, tmp_path: Path) -> None:
        llm = FakeLLM(
            [
                scripted_tool_message(("read_file", {"path": "../../etc/passwd"})),
                "Path blocked.",
            ]
        )
        agent = CodingAgent(llm=llm, config=CodingAgentConfig(workspace_root=tmp_path))
        result = agent.run("read outside")
        observation = next(m.content for m in result.messages if m.role == "tool")
        assert observation.startswith("ERROR:") and "escapes the workspace" in observation

    def test_todo_state_is_session_observable(self, tmp_path: Path) -> None:
        agent, _llm = make_agent(tmp_path)
        agent.run("Add a multiply function.")
        rendered = agent.todos.render()
        assert "[x] add multiply" in rendered
