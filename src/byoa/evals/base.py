"""A tiny deterministic evaluation harness for *our* agents.

Not a scientific benchmark — a feedback loop. Each task builds a controlled
workspace, replays a scripted model, and checks the end state with plain
Python. Metrics: task success, turns used, tool errors.
"""

from __future__ import annotations

import tempfile
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from byoa.agent import AgentLoop, AgentResult
from byoa.llm import FakeLLM, ScriptItem
from byoa.tools import ToolRegistry


@dataclass
class TaskSpec:
    """One deterministic scenario.

    Verification: either a legacy ``check`` callable OR (preferred) a list of
    :class:`~byoa.evals.graders.Grader` objects. When graders are present they
    run against a GradeContext and all must pass.
    """

    name: str
    prompt: str
    script: list[ScriptItem]
    setup: Callable[[Path], None] = lambda root: None
    tools: Callable[[Path], ToolRegistry] = lambda root: ToolRegistry()
    check: Callable[[Path, AgentResult], bool] | None = None
    graders: Sequence[Any] = ()
    # Duck-typed escape hatch for tasks that manage their own execution
    # (e.g. RAG pipelines): returns a ready-made TaskResult.
    custom_runner: Callable[[], TaskResult] | None = None
    system_prompt: str = "You are a helpful agent."
    max_turns: int = 10


@dataclass
class TaskResult:
    task_name: str
    success: bool
    turns: int
    tool_errors: int
    stop_reason: str
    detail: str = ""


@dataclass
class EvalReport:
    rows: list[TaskResult] = field(default_factory=list)

    @property
    def success_rate(self) -> float:
        if not self.rows:
            return 0.0
        return sum(1 for r in self.rows if r.success) / len(self.rows)

    def render(self) -> str:
        lines = [f"{'task':<32} {'ok':>4} {'turns':>6} {'errors':>7}  stop"]
        for row in self.rows:
            lines.append(
                f"{row.task_name:<32} {('yes' if row.success else 'NO'):>4} "
                f"{row.turns:>6} {row.tool_errors:>7}  {row.stop_reason}"
            )
        lines.append("")
        lines.append(f"success rate: {self.success_rate:.0%} ({len(self.rows)} tasks)")
        return "\n".join(lines)


def run_task(spec: TaskSpec) -> TaskResult:
    """Execute one task against a fresh temporary workspace."""
    if spec.custom_runner is not None:
        return spec.custom_runner()
    with tempfile.TemporaryDirectory(prefix="byoa-eval-") as tmp:
        workspace = Path(tmp)
        spec.setup(workspace)

        llm = FakeLLM(spec.script)
        registry = spec.tools(workspace)
        agent = AgentLoop(
            llm,
            registry,
            system_prompt=spec.system_prompt,
            max_turns=spec.max_turns,
        )
        result = agent.run(spec.prompt)
        try:
            if getattr(spec, "graders", None):
                from byoa.evals.graders import GradeContext, run_graders

                context = GradeContext(
                    output=result.output,
                    messages=result.messages,
                    trace=result.trace,
                    workspace=workspace,
                )
                results = run_graders(spec.graders, context)
                ok = all(r.passed for r in results)
                detail = "; ".join(
                    f"{r.name}: {r.detail}" for r in results if not r.passed
                )
            else:
                assert spec.check is not None
                ok = bool(spec.check(workspace, result))
                detail = ""
        except Exception as exc:  # noqa: BLE001 - checker bugs must not crash reports
            ok, detail = False, f"checker raised {type(exc).__name__}: {exc}"

        return TaskResult(
            task_name=spec.name,
            success=ok,
            turns=result.turns,
            tool_errors=result.trace.tool_errors(),
            stop_reason=result.stop_reason,
            detail=detail or result.output[:200],
        )


def run_suite(specs: list[TaskSpec]) -> EvalReport:
    report = EvalReport()
    for spec in specs:
        report.rows.append(run_task(spec))
    return report
