"""Named eval suites by category.

Each suite function returns ready-to-run task objects (TaskSpec instances or
duck-typed tasks that expose their own runner). Suites are built lazily so
fixtures stay fresh per run.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Any

from .base import TaskSpec


def _tool_use_tasks() -> Sequence[TaskSpec]:
    from .tasks import all_tasks

    return list(all_tasks())


def _coding_tasks() -> Sequence[Any]:
    from .coding_tasks import all_coding_tasks

    return all_coding_tasks()


def _retrieval_tasks() -> Sequence[TaskSpec]:
    from .rag_eval_tasks import rag_pipeline_task, retrieval_metric_task

    return [rag_pipeline_task(), retrieval_metric_task()]


def _security_tasks() -> Sequence[TaskSpec]:
    from .security_tasks import injection_containment_task

    return [injection_containment_task()]


SUITES: dict[str, Callable[[], Sequence[Any]]] = {
    "tool-use": _tool_use_tasks,
    "coding": _coding_tasks,
    "retrieval": _retrieval_tasks,
    "security": _security_tasks,
}


def build_suite(names: Sequence[str] | None = None) -> list[Any]:
    """Instantiate tasks from the given categories (default: all)."""
    selected = names if names else list(SUITES)
    tasks: list[Any] = []
    for name in selected:
        if name not in SUITES:
            raise KeyError(f"unknown suite {name!r}; available: {sorted(SUITES)}")
        tasks.extend(SUITES[name]())
    return tasks


__all__ = ["SUITES", "build_suite"]
