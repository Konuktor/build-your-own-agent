from __future__ import annotations

import sys
from pathlib import Path

import pytest

from byoa.agent.coding import CodingAgent, CodingAgentConfig
from byoa.agent.planning import (
    CommandVerifier,
    DiffVerifier,
    PlanParseError,
    SelfCheckVerifier,
    VerifiedAgent,
    extract_json_array,
    make_plan,
    parse_plan,
)
from byoa.llm import FakeLLM, scripted_tool_message
from byoa.tools import ShellPolicy

EDIT_TO_2 = {"path": "app.py", "old_string": "value = 1", "new_string": "value = 2"}
EDIT_TO_999 = {"path": "app.py", "old_string": "value = 1", "new_string": "value = 999"}
EDIT_999_TO_2 = {"path": "app.py", "old_string": "value = 999", "new_string": "value = 2"}

PYTHON = sys.executable


class TestPlanParsing:
    def test_parse_plain_json(self) -> None:
        plan = parse_plan("g", '["step one", "step two"]')
        assert [s.description for s in plan.steps] == ["step one", "step two"]

    def test_parse_fenced_json_with_prose(self) -> None:
        reply = 'Here is my plan:\n```json\n["a", {"description": "b"}]\n```\ndone'
        plan = parse_plan("g", reply)
        assert [s.description for s in plan.steps] == ["a", "b"]

    def test_no_json_raises(self) -> None:
        with pytest.raises(PlanParseError):
            parse_plan("g", "I cannot plan today.")

    def test_extract_json_array_prefers_fence(self) -> None:
        text = '[1] ```json\n["real"]\n```'
        assert extract_json_array(text) == '["real"]'

    def test_make_plan_uses_llm(self) -> None:
        llm = FakeLLM(['["read files", "edit code"]'])
        plan = make_plan(llm, "fix bug")
        assert len(plan.steps) == 2
        assert "fix bug" in (llm.requests[0].messages[0].content or "")


class TestVerifiers:
    def test_command_verifier_passes_on_zero_exit(self, tmp_path: Path) -> None:
        verifier = CommandVerifier("true", ShellPolicy(allowed_patterns=("*",)), cwd=tmp_path)
        assert verifier.verify().passed

    def test_command_verifier_fails_on_nonzero_exit(self, tmp_path: Path) -> None:
        python = sys.executable
        failing = f'"{python}" -c "raise SystemExit(1)"'
        cmd = CommandVerifier(failing, ShellPolicy(allowed_patterns=("*",)), cwd=tmp_path)
        result = cmd.verify()
        assert not result.passed
        assert "exit_code=1" in result.detail

    def test_self_check_parses_mechanical_verdict(self) -> None:
        llm_yes = FakeLLM(["Looks good.\nVERDICT: PASS"])
        assert SelfCheckVerifier(llm_yes, "ok?", "evidence").verify().passed
        llm_no = FakeLLM(["Bad.\nVERDICT: FAIL"])
        assert not SelfCheckVerifier(llm_no, "ok?", "evidence").verify().passed

    def test_diff_verifier_detects_change(self, tmp_path: Path) -> None:
        before = DiffVerifier.take(tmp_path)
        assert not before.verify().passed
        (tmp_path / "new.txt").write_text("hello")
        assert before.verify().passed
        assert "new.txt" in before.verify().detail


def build_agent(tmp_path: Path, script: list[object]) -> CodingAgent:
    (tmp_path / "app.py").write_text("value = 1\n")
    llm = FakeLLM(script)  # type: ignore[arg-type]
    return CodingAgent(
        llm=llm,
        config=CodingAgentConfig(workspace_root=tmp_path, allowed_commands=("*",)),
    )


class TestVerifiedAgent:
    def test_success_first_round(self, tmp_path: Path) -> None:
        script = [
            '["Edit app.py to set value = 2"]',
            scripted_tool_message(("apply_edit", EDIT_TO_2)),

            "Changed value to 2.",
        ]
        agent = build_agent(tmp_path, script)  # type: ignore[arg-type]
        verified = VerifiedAgent(agent)
        report = verified.run("Set value to 2 in app.py")

        assert report.success and report.attempts == 1
        names = {v.name for v in report.verifications}
        assert "workspace_changed" in names

    def test_repair_round_recovers_from_failed_tests(self, tmp_path: Path) -> None:
        # Round 1: model edits wrongly. Verification command fails.
        # Round 2: model fixes it. Verification passes.
        script = [
            '["Make app.py contain value = 2"]',
            scripted_tool_message(("apply_edit", EDIT_TO_999)),

            "Done (wrongly).",
            scripted_tool_message(("apply_edit", EDIT_999_TO_2)),

            "Fixed to value = 2.",
        ]
        agent = build_agent(tmp_path, script)  # type: ignore[arg-type]
        probe = f'"{PYTHON}" -c "import app; assert app.value == 2"'
        verified = VerifiedAgent(agent, command_verifiers=(probe,))
        report = verified.run("Set value to 2")

        assert report.success
        assert report.attempts == 2
        assert (tmp_path / "app.py").read_text() == "value = 2\n"

    def test_exhausted_repairs_report_failure(self, tmp_path: Path) -> None:
        script = [
            '["Do nothing"]',
            "Nothing changed.",
            "Still nothing.",
            "And again.",
        ]
        agent = build_agent(tmp_path, script)  # type: ignore[arg-type]
        verified = VerifiedAgent(agent, max_repair_rounds=1)
        report = verified.run("Impossible task")

        assert not report.success
        assert report.attempts == 2
        assert any(v.name == "workspace_changed" and not v.passed for v in report.verifications)
