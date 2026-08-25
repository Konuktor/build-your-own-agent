from __future__ import annotations

from byoa.evals.coding_tasks import all_coding_tasks, run_coding_suite


def test_all_fixture_coding_tasks_pass_with_clean_traces() -> None:
    report = run_coding_suite(all_coding_tasks())
    assert report.success_rate == 1.0, report.render()
    for row in report.rows:
        assert row.tool_errors == 0, f"{row.task_name}: {row.detail}"
        assert row.stop_reason == "completed"


def test_bugfix_task_actually_edits_the_file() -> None:
    from byoa.evals.coding_tasks import run_coding_task, simple_bug_fix

    result = run_coding_task(simple_bug_fix())
    assert result.success
