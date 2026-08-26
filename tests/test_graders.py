"""Section 15: graders (each with happy + failure paths), TaskSpec
integration, and the regression comparison script logic."""

from __future__ import annotations

from pathlib import Path

from byoa.agent.trace import Trace
from byoa.evals.base import run_task
from byoa.evals.graders import (
    CitationValidity,
    Contains,
    Custom,
    ExactMatch,
    FileState,
    GradeContext,
    NoToolErrors,
    NumericClose,
    RegexMatch,
    StructuredOutput,
    ToolSequence,
    run_graders,
)


def context(output: str = "", *, trace: Trace | None = None,
            workspace: Path | None = None) -> GradeContext:
    return GradeContext(output=output, messages=[], trace=trace, workspace=workspace)


class TestBasicGraders:
    def test_exact_match_case_insensitive_default(self) -> None:
        assert ExactMatch("Hello").grade(context("hello")).passed
        assert not ExactMatch("Hello", case_sensitive=True).grade(context("hello")).passed

    def test_contains_all_and_any(self) -> None:
        gate = Contains(all_of=("alpha", "beta"))
        assert gate.grade(context("alpha + beta")).passed
        assert not gate.grade(context("alpha only")).passed

        any_gate = Contains(any_of=("x", "y"))
        assert any_gate.grade(context("has y")).passed
        assert not any_gate.grade(context("neither")).passed

    def test_regex(self) -> None:
        assert RegexMatch(r"\d{4}-\d{2}").grade(context("date 2026-08-25 ok")).passed
        assert not RegexMatch(r"^\d+$").grade(context("abc123")).passed

    def test_numeric_close(self) -> None:
        assert NumericClose(42, tolerance=0.5).grade(context("answer: 42.3")).passed
        assert not NumericClose(42).grade(context("answer: 43")).passed


class TestStructuredGrader:
    def test_valid_json_with_types(self) -> None:
        ctx = context('{"ok": true, "score": 0.9, "tags": ["a"]}')
        gate = StructuredOutput({"ok": "boolean", "score": "number", "tags": "array"})
        assert gate.grade(ctx).passed

    def test_missing_key_and_wrong_type(self) -> None:
        gate = StructuredOutput({"ok": "boolean", "name": "string"})
        result = gate.grade(context('{"ok": "yes"}'))
        assert not result.passed
        assert "missing key 'name'" in result.detail
        assert "should be boolean" in result.detail

    def test_no_json_detected(self) -> None:
        assert not StructuredOutput({"a": "string"}).grade(context("plain text")).passed


def build_trace(calls: list[str], *, errors: int = 0) -> Trace:
    trace = Trace()
    for name in calls:
        trace.add("tool_call", 1, name=name, arguments={})
        outcome = "ERROR: x" if errors > 0 and name == calls[-1] else "fine"
        if errors > 0 and name == calls[-1]:
            errors -= 1
        trace.add("tool_result", 1, output=outcome)
    return trace


class TestTraceGraders:
    def test_tool_sequence_subsequence_match(self) -> None:
        trace = build_trace(["read_file", "grep_search", "apply_edit"])
        assert ToolSequence(("read_file", "apply_edit")).grade(
            context(trace=trace)
        ).passed
        failed = ToolSequence(("apply_edit", "read_file")).grade(context(trace=trace))
        assert not failed.passed

    def test_no_tool_errors_counts_denied_and_errors(self) -> None:
        trace = build_trace(["a", "b"], errors=2)
        assert NoToolErrors().grade(context(trace=trace)).passed is False
        assert NoToolErrors(allowed_errors=2).grade(context(trace=trace)).passed


class TestCitationAndFileGraders:
    def test_citation_validity(self) -> None:
        gate = CitationValidity(valid_ids=frozenset({"E1", "E2"}))
        good = gate.grade(context("Fact one [E1] and [E2]."))
        assert good.passed
        fabricated = gate.grade(context("Claim [E9] plus [E1]."))
        assert not fabricated.passed
        assert "E9" in fabricated.detail
        none_at_all = gate.grade(context("no citations here"))
        assert not none_at_all.passed

    def test_file_state(self, tmp_path: Path) -> None:
        (tmp_path / "out.txt").write_text("value = 2\n")
        gate = FileState("out.txt", contains=("value = 2",), excludes=("value = 999",))
        assert gate.grade(context(workspace=tmp_path)).passed
        bad = FileState("out.txt", excludes=("2",))
        assert not bad.grade(context(workspace=tmp_path)).passed
        missing = FileState("ghost.txt")
        assert not missing.grade(context(workspace=tmp_path)).passed


class TestCustomAndRunners:
    def test_custom_bool_and_result(self) -> None:
        assert Custom(lambda _ctx: True, label="yes").grade(context()).passed
        from byoa.evals.graders import GraderResult

        rich = Custom(lambda _ctx: GraderResult("rich", False, "why"), label="rich")
        result = rich.grade(context())
        assert not result.passed and result.detail == "why"

    def test_run_graders_aggregates(self) -> None:
        results = run_graders(
            [ExactMatch("hi"), Contains(("h",))], context("hi")
        )
        assert all(r.passed for r in results)


class TestTaskSpecIntegration:
    def test_task_using_graders_instead_of_check(self) -> None:
        from byoa.evals.base import TaskSpec

        spec = TaskSpec(
            name="grader-task",
            prompt="say the magic word",
            script=["banana"],
            graders=[Contains(("banana",)), NoToolErrors()],
        )

        result = run_task(spec)
        assert result.success

    def test_failing_grader_reports_which_one(self) -> None:
        from byoa.evals.base import TaskSpec
        from byoa.evals.graders import ExactMatch as EM

        spec = TaskSpec(
            name="failing-grader",
            prompt="x",
            script=["actual"],
            graders=[EM("expected")],
        )
        result = run_task(spec)
        assert not result.success
        assert "exact-match" in result.detail or "got" in result.detail


class TestSuiteRegistry:
    def test_registry_lists_categories(self) -> None:
        from byoa.evals.suites import SUITES

        for category in ("tool-use", "coding", "retrieval", "security"):
            assert category in SUITES
            assert SUITES[category], f"{category} must not be empty"
