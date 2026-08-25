"""Section 05 deepening: typed plan tasks with dependencies, objective
verifiers, per-attempt repair records, and the claim-vs-verification rule."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from byoa.agent.planning import (
    AttemptRecord,
    CallbackVerifier,
    CommandVerifier,
    FileVerifier,
    Plan,
    PlanParseError,
    PlanStep,
    PlanTask,
    StructuredOutputVerifier,
    VerifiedAgent,
    parse_plan,
)
from byoa.llm import FakeLLM
from byoa.tools import ShellPolicy

PYTHON = sys.executable

EDIT_TO_999 = {
    "path": "app.py",
    "old_string": "value = 1",
    "new_string": "value = 999",
}
EDIT_999_TO_2 = {
    "path": "app.py",
    "old_string": "value = 999",
    "new_string": "value = 2",
}


class TestPlanDag:
    def test_string_list_still_parses_to_auto_ids(self) -> None:
        plan = parse_plan("g", '["a", "b"]')
        assert [t.id for t in plan.tasks] == ["t1", "t2"]
        assert plan.execution_order()[0].id == "t1"

    def test_rich_json_builds_dag(self) -> None:
        reply = """
        ```json
        [
          {"id": "read", "description": "read files"},
          {"id": "edit", "description": "edit code", "depends_on": ["read"]},
          {"id": "test", "description": "run tests", "depends_on": ["edit"]}
        ]
        ```
        """
        plan = parse_plan("g", reply)
        order = [t.id for t in plan.execution_order()]
        assert order == ["read", "edit", "test"]
        rendered = plan.render()
        assert "[edit] edit code (after read)" in rendered

    def test_unknown_dependency_rejected_eagerly(self) -> None:
        with pytest.raises(PlanParseError, match="unknown task"):
            Plan(
                goal="g",
                tasks=[PlanTask(id="a", description="x", depends_on=("ghost",))],
            ).execution_order()

    def test_cycle_detected(self) -> None:
        cycle = [
            PlanTask(id="a", description="a", depends_on=("b",)),
            PlanTask(id="b", description="b", depends_on=("a",)),
        ]
        plan = Plan(goal="g", steps=[PlanStep(description=d) for d in ("a", "b")], tasks=cycle)
        # parse_plan validates eagerly; direct construction validates on call
        with pytest.raises(PlanParseError, match="cycle"):
            plan.execution_order()


class TestObjectiveVerifiers:
    def make_ws(self, tmp_path: Path) -> Path:
        (tmp_path / "app.py").write_text("value = 2\nsecret = 'nope'\n")
        return tmp_path

    def test_file_verifier_contains_and_excludes(self, tmp_path: Path) -> None:
        root = self.make_ws(tmp_path)
        gate = FileVerifier(root, "app.py", contains=("value = 2",), excludes=("secret =",))
        result = gate.verify()
        assert not result.passed and "forbidden" in result.detail

        good = FileVerifier(root, "app.py", contains=("value = 2",))
        assert good.verify().passed

    def test_file_verifier_missing_file_fails_cleanly(self, tmp_path: Path) -> None:
        gate = FileVerifier(tmp_path, "ghost.py")
        assert not gate.verify().passed

    def test_structured_output_verifier_checks_types(self) -> None:
        llm_ok = FakeLLM(['{"tests_passed": true, "failures": []}'])
        gate = StructuredOutputVerifier(
            llm_ok, "did tests pass?", {"tests_passed": "boolean", "failures": "array"}
        )
        assert gate.verify().passed

        llm_wrong_type = FakeLLM(['{"tests_passed": "yes"}'])
        bad = StructuredOutputVerifier(llm_wrong_type, "q?", {"tests_passed": "boolean"})
        result = bad.verify()
        assert not result.passed and "should be boolean" in result.detail

        llm_not_json = FakeLLM(["I refuse."])
        refused = StructuredOutputVerifier(llm_not_json, "q?", {"k": "string"}).verify()
        assert not refused.passed and "JSON" in refused.detail

    def test_structured_output_non_json_fails_cleanly(self) -> None:
        llm = FakeLLM(["I cannot produce JSON."])
        result = StructuredOutputVerifier(llm, "q?", {"k": "string"}).verify()
        assert not result.passed

    def test_callback_verifier_wraps_bool_and_result(self) -> None:
        always_true = CallbackVerifier("cb_true", lambda: True)
        assert always_true.verify().passed

        from byoa.agent.planning import VerificationResult

        rich = CallbackVerifier(
            "cb_rich", lambda: VerificationResult(name="cb_rich", passed=False, detail="why")
        )
        outcome = rich.verify()
        assert not outcome.passed and outcome.detail == "why"

    def test_command_verifier_smoke(self, tmp_path: Path) -> None:
        gate = CommandVerifier("true", ShellPolicy(allowed_patterns=("*",)), cwd=tmp_path)
        assert gate.verify().passed


class TestClaimNotVerification:
    def test_self_check_only_configuration_rejected(self, tmp_path: Path) -> None:
        from byoa.agent.coding import CodingAgent, CodingAgentConfig
        from byoa.llm import scripted_tool_message

        agent = CodingAgent(
            llm=FakeLLM([scripted_tool_message(("noop", {}))]),
            config=CodingAgentConfig(workspace_root=tmp_path),
        )
        with pytest.raises(ValueError, match="claim.*not verification|OBJECTIVE"):
            VerifiedAgent(agent, require_diff=False, self_check_questions=("done?",))


class TestRepairTracking:
    def test_attempt_records_capture_failed_gates(self, tmp_path: Path) -> None:
        from byoa.agent.coding import CodingAgent, CodingAgentConfig
        from byoa.llm import scripted_tool_message

        (tmp_path / "app.py").write_text("value = 1\n")

        script = [
            '["set value to 2"]',
            scripted_tool_message(("apply_edit", EDIT_TO_999)),
            "Done wrongly.",
            scripted_tool_message(("apply_edit", EDIT_999_TO_2)),
            "Fixed.",
        ]
        agent = CodingAgent(
            llm=FakeLLM(script),
            config=CodingAgentConfig(workspace_root=tmp_path, allowed_commands=("*",)),
        )
        file_gate = FileVerifier(tmp_path, "app.py", contains=("value = 2",), excludes=("999",))

        verified = VerifiedAgent(
            agent,
            file_verifiers=(file_gate,),
            command_verifiers=(f'"{PYTHON}" -c "import app; assert app.value == 2"',),
        )
        report = verified.run("Set value to 2")

        assert report.success
        assert report.attempts == 2
        assert len(report.attempt_records) == 2
        first = report.attempt_records[0]
        assert isinstance(first, AttemptRecord)
        assert first.failed_gates, "first attempt must have recorded its failures"
        assert any("command:" in g or "file:" in g for g in first.failed_gates)
