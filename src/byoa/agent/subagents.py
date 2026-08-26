"""Subagents, agent-as-tool delegation, and handoffs.

Design principles:

- Agents differ because of TOOLS + INSTRUCTIONS + CONTEXT + RESPONSIBILITY,
  never decorative names.
- Context isolation is explicit: a child receives the delegated *task* plus
  exactly the context strings the parent attaches — never the parent's
  conversation history or its other children's outputs.
- Every delegation produces a provenance record (who ran, input, output,
  stop reason, trace).
- A ``handoff`` subagent terminates an orchestration: its final output IS the
  parent run's answer.
"""

from __future__ import annotations

import concurrent.futures
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from byoa.agent import AgentLoop, Trace
from byoa.llm import LLM
from byoa.tools import ToolRegistry


@dataclass(frozen=True)
class SubagentSpec:
    name: str
    instructions: str
    tool_names: tuple[str, ...] = ()
    max_turns: int = 8
    handoff: bool = False


@dataclass
class DelegationRecord:
    agent: str
    input_task: str
    context_given: str
    output: str
    stop_reason: str
    turns: int
    tool_errors: int
    trace: Trace | None = None


def _scoped_registry(registry: ToolRegistry, tool_names: Sequence[str]) -> ToolRegistry:
    """A child sees ONLY its declared tools — capability scoping."""
    scoped = ToolRegistry(max_parallel_workers=registry.max_parallel_workers)
    for name in tool_names:
        try:
            scoped.register(registry.get(name))
        except KeyError as exc:
            raise KeyError(
                f"subagent spec references unknown tool {name!r}"
            ) from exc
    return scoped


class SubagentRunner:
    def __init__(
        self,
        llm: LLM,
        registry: ToolRegistry,
        specs: Mapping[str, SubagentSpec],
        *,
        on_record: Callable[[DelegationRecord], None] | None = None,
        llm_for: Callable[[str], LLM] | None = None,
    ) -> None:
        """``llm_for`` optionally routes a different LLM per subagent name
        (useful for cost tiering and for deterministic parallel tests)."""
        self._llm = llm
        self._llm_for = llm_for
        self._registry = registry
        self._specs = dict(specs)
        self.on_record = on_record
        self.records: list[DelegationRecord] = []

    def run(self, spec_name: str, task: str, *, context: str = "") -> DelegationRecord:
        spec = self._specs.get(spec_name)
        if spec is None:
            raise KeyError(f"unknown subagent {spec_name!r}")
        chosen_llm = self._llm_for(spec_name) if self._llm_for else self._llm
        loop = AgentLoop(
            chosen_llm,
            _scoped_registry(self._registry, spec.tool_names),
            system_prompt=spec.instructions,
            max_turns=spec.max_turns,
        )
        user_content = task if not context else f"{task}\n\nContext from caller:\n{context}"
        result = loop.run(user_content)
        record = DelegationRecord(
            agent=spec.name,
            input_task=task,
            context_given=context,
            output=result.output,
            stop_reason=result.stop_reason,
            turns=result.turns,
            tool_errors=result.trace.tool_errors(),
            trace=result.trace,
        )
        self.records.append(record)
        if self.on_record:
            self.on_record(record)
        return record


class Orchestrator:
    """Parent-side helpers: delegate-as-step and agent-as-tool."""

    def __init__(self, runner: SubagentRunner) -> None:
        self.runner = runner

    def delegate(self, spec_name: str, task: str, *, context: str = "") -> str:
        return self.runner.run(spec_name, task, context=context).output

    def run_with_handoffs(self, plan: Sequence[tuple[str, str]]) -> str | None:
        """Execute steps in order; a handoff step's output ends the run.

        Returns the LAST step's output when no handoff fires."""
        last: str | None = None
        for spec_name, task in plan:
            record = self.runner.run(spec_name, task)
            last = record.output
            if self.runner._specs[spec_name].handoff:
                return record.output
        return last

    def as_tool(self, spec_name: str, description: str,
                schema: dict[str, Any] | None = None) -> Any:
        """Expose a subagent AS A TOOL to another agent's registry."""
        from byoa.tools import make_tool

        parameters = schema or {
            "type": "object",
            "properties": {"task": {"type": "string"}},
            "required": ["task"],
        }

        def run_subagent(args: dict[str, Any]) -> str:
            task = str(args.get("task", ""))
            context = str(args.get("context", ""))
            return self.delegate(spec_name, task, context=context)

        return make_tool(
            name=f"delegate_{spec_name}",
            description=description,
            parameters=parameters,
            func=run_subagent,
        )


@dataclass
class ParallelResult:
    spec_name: str
    task: str
    output: str = ""
    error: str = ""
    success: bool = False
    stop_reason: str = ""


def run_parallel(
    runner: SubagentRunner,
    tasks: Sequence[tuple[str, str]],
    *,
    max_workers: int = 4,
    per_child_timeout_s: float | None = None,
) -> list[ParallelResult]:
    """Fan out independent delegations; order preserved; failures isolated.

    Independence is the CALLER's judgment — never inferred. One child failing
    (or timing out) must not cancel siblings.
    """
    if not tasks:
        return []

    def run_one(spec_name: str, task: str) -> ParallelResult:
        try:
            record = runner.run(spec_name, task)
            return ParallelResult(
                spec_name=spec_name,
                task=task,
                output=record.output,
                success=record.stop_reason == "completed",
                stop_reason=record.stop_reason,
            )
        except Exception as exc:  # noqa: BLE001 - aggregated per child
            return ParallelResult(
                spec_name=spec_name, task=task,
                error=f"{type(exc).__name__}: {exc}",
            )

    workers = min(max_workers, len(tasks))
    results: list[ParallelResult | None] = [None] * len(tasks)
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {
            pool.submit(run_one, spec, task): index
            for index, (spec, task) in enumerate(tasks)
        }
        for future in concurrent.futures.as_completed(futures):
            index = futures[future]
            try:
                if per_child_timeout_s is not None:
                    results[index] = future.result(timeout=per_child_timeout_s)
                else:
                    results[index] = future.result()
            except concurrent.futures.TimeoutError:
                results[index] = ParallelResult(
                    spec_name=tasks[index][0], task=tasks[index][1],
                    error=f"timed out after {per_child_timeout_s}s",
                )
            except Exception as exc:  # noqa: BLE001
                results[index] = ParallelResult(
                    spec_name=tasks[index][0], task=tasks[index][1],
                    error=f"{type(exc).__name__}: {exc}",
                )
    return [r for r in results if r is not None]


ThreadPoolExecutor = concurrent.futures.ThreadPoolExecutor


__all__ = [
    "DelegationRecord",
    "Orchestrator",
    "ParallelResult",
    "SubagentRunner",
    "SubagentSpec",
    "run_parallel",
]
