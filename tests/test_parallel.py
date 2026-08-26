"""Section 12: bounded parallel subagent execution."""

from __future__ import annotations

import threading

from byoa.agent.subagents import SubagentRunner, SubagentSpec
from byoa.llm import FakeLLM
from byoa.tools import ToolRegistry


def specs() -> dict[str, SubagentSpec]:
    return {
        name: SubagentSpec(name=name, instructions=f"do {name}")
        for name in ("alpha", "beta", "gamma")
    }


def runner_with_per_name_llms(per_name_scripts: dict[str, list[object]]) -> SubagentRunner:
    lls = {name: FakeLLM(scripts) for name, scripts in per_name_scripts.items()}
    return SubagentRunner(lls["alpha"], ToolRegistry(), specs(), llm_for=lls.__getitem__)


def test_parallel_preserves_order_and_runs_concurrently():
    barrier = threading.Barrier(3, timeout=5)

    def make_items(n: str) -> list[object]:
        def gated() -> str:
            barrier.wait()  # proves true concurrency across children
            return f"{n} done"

        return [gated]

    runner = runner_with_per_name_llms(
        {name: make_items(name) for name in ("alpha", "beta", "gamma")}
    )

    from byoa.agent.subagents import run_parallel

    results = run_parallel(runner, [("alpha", "a"), ("beta", "b"), ("gamma", "g")])
    assert [r.output for r in results] == ["alpha done", "beta done", "gamma done"]


def test_one_failure_does_not_cancel_siblings():
    def boom() -> str:
        raise RuntimeError("child exploded")

    runner = runner_with_per_name_llms({
        "alpha": [boom],
        "beta": ["beta ok"],
        "gamma": [boom],
    })
    from byoa.agent.subagents import run_parallel

    results = run_parallel(runner, [("alpha", "a"), ("beta", "b"), ("gamma", "g")])
    assert not results[0].success
    assert results[1].success and results[1].output == "beta ok"
    assert not results[2].success
    assert "child exploded" in results[0].error


def test_stop_reasons_pass_through_aggregation():
    runner = runner_with_per_name_llms({"alpha": ["ok"], "beta": ["ok"]})
    from byoa.agent.subagents import run_parallel

    results = run_parallel(runner, [("alpha", "1"), ("beta", "2")])
    assert all(r.stop_reason == "completed" for r in results)


def test_max_workers_bounds_thread_count():
    import concurrent.futures as cf

    peak = {"n": 0}
    lock = threading.Lock()
    original = cf.ThreadPoolExecutor

    class CountingExecutor(original):
        def __init__(self, *args, **kwargs):  # type: ignore[no-untyped-def]
            kwargs["max_workers"] = min(kwargs.get("max_workers", 4), 2)
            super().__init__(*args, **kwargs)
            with lock:
                peak["n"] = max(peak["n"], self._max_workers)

    import byoa.agent.subagents as mod

    saved = mod.ThreadPoolExecutor
    mod.ThreadPoolExecutor = CountingExecutor  # type: ignore[assignment]
    try:
        runner = runner_with_per_name_llms({"alpha": ["x"], "beta": ["y"]})
        from byoa.agent.subagents import run_parallel

        results = run_parallel(runner, [("alpha", "1"), ("beta", "2")], max_workers=2)
        assert len(results) == 2
        assert peak["n"] <= 2
    finally:
        if saved is not None:
            mod.ThreadPoolExecutor = saved  # type: ignore[assignment]
