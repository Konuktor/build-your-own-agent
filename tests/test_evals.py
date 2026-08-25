from __future__ import annotations

from byoa.evals import all_tasks, run_suite, run_task
from byoa.evals.base import TaskSpec


def test_all_example_tasks_succeed() -> None:
    report = run_suite(all_tasks())
    assert report.success_rate == 1.0, report.render()
    for row in report.rows:
        assert row.tool_errors == 0 or row.task_name == "recover-from-tool-error"


def test_recover_task_tolerates_exactly_one_tool_error() -> None:
    spec = next(t for t in all_tasks() if t.name == "recover-from-tool-error")
    result = run_task(spec)
    assert result.success
    assert result.tool_errors == 1


def test_failing_check_is_reported_not_raised() -> None:
    def boom(root: object, result: object) -> bool:
        raise RuntimeError("checker bug")

    spec = TaskSpec(name="broken-check", prompt="x", script=["done"], check=boom)
    result = run_task(spec)
    assert not result.success
    assert "checker raised" in result.detail


def test_report_render_contains_success_rate() -> None:
    report = run_suite(all_tasks()[:2])
    rendered = report.render()
    assert "success rate: 100%" in rendered
