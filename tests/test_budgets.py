"""Section 18: run budgets across every axis + caching policy classes."""

from __future__ import annotations

from byoa.agent import AgentLoop
from byoa.agent.limits import RunLimits
from byoa.budget import (
    BudgetTracker,
    CompletionCache,
    RunBudget,
    SearchResultCache,
)
from byoa.llm import FakeLLM, Usage, scripted_tool_message
from byoa.tools import ToolRegistry, make_tool


class TestBudgetTracker:
    def test_each_axis_trips_independently(self) -> None:
        tracker = BudgetTracker(budget=RunBudget(max_model_calls=2))
        tracker.record_model_call()
        tracker.record_model_call()
        assert tracker.violation() is None
        tracker.record_model_call(Usage(input_tokens=5, output_tokens=5))
        v = tracker.violation()
        assert v is not None and v.axis == "model_calls"

    def test_token_accounting_from_usage_objects(self) -> None:
        tracker = BudgetTracker(budget=RunBudget(max_total_tokens=100))
        tracker.record_model_call(Usage(input_tokens=60, output_tokens=45))
        v = tracker.violation()
        assert v is not None and v.axis == "tokens"
        assert tracker.total_tokens == 105

    def test_elapsed_axis_with_injected_clock(self) -> None:
        ticks = iter([0.0, 0.0, 100.0])
        tracker = BudgetTracker(
            budget=RunBudget(max_elapsed_s=50), clock=lambda: next(ticks)
        )
        assert tracker.violation() is None
        violation = tracker.violation()
        assert violation is not None and violation.axis == "elapsed_s"

    def test_snapshot_reports_all_axes(self) -> None:
        tracker = BudgetTracker(clock=lambda: 7.0)
        tracker.record_model_call(Usage(input_tokens=3, output_tokens=4))
        snapshot = tracker.snapshot()
        assert snapshot["model_calls"] == 1
        assert snapshot["total_tokens"] == 7
        assert snapshot["elapsed_s"] == 0


class TestAgentLoopBudgetIntegration:
    def _registry(self) -> ToolRegistry:
        registry = ToolRegistry()
        registry.register(make_tool("echo", "", {"type": "object"}, lambda a: "x"))
        return registry

    def test_model_call_budget_stops_run(self) -> None:
        llm = FakeLLM([scripted_tool_message(("echo", {})) for _ in range(6)])
        tracker = BudgetTracker(budget=RunBudget(max_model_calls=2))
        agent = AgentLoop(llm, self._registry(), system_prompt="",
                          limits=RunLimits(max_turns=10), budget_tracker=tracker)
        result = agent.run("loop")
        assert result.stop_reason == "budget_exceeded"
        # exactly the allowed calls were made (violation trips on the 3rd)
        assert tracker.model_calls == 3

    def test_token_budget_accumulates_usage_then_stops(self) -> None:
        llm = FakeLLM([
            scripted_tool_message(("echo", {"x": i}), content=None)
            for i in range(8)
        ])

        tracker = BudgetTracker(budget=RunBudget(max_total_tokens=4))
        agent = AgentLoop(llm, self._registry(), system_prompt="",
                          limits=RunLimits(max_turns=12), budget_tracker=tracker)
        result = agent.run("burn tokens")

        assert result.stop_reason == "budget_exceeded"
        assert tracker.total_tokens >= 4
        assert tracker.total_tokens % 2 == 0  # FakeLLM reports 1in+1out per call


class TestCachingPolicies:
    def test_completion_cache_hits_only_for_identical_temperature0_calls(self):
        calls = {"n": 0}
        inner = FakeLLM(["answer"])

        class Counting:
            def complete(self, messages, **kwargs):  # type: ignore[no-untyped-def]
                calls["n"] += 1
                return inner.complete(messages, **kwargs)

        cache = CompletionCache(Counting())
        messages = [scripted_tool_message(("noop", {}))]

        first = cache.complete(messages, temperature=0.0)
        second = cache.complete(messages, temperature=0.0)
        assert first is second
        assert (cache.stats.hits, cache.stats.misses) == (1, 1)
        assert calls["n"] == 1

    def test_nonzero_temperature_bypasses_cache(self):
        calls = {"n": 0}
        inner = FakeLLM(["a", "b"])

        class Counting:
            def complete(self, messages, **kwargs):  # type: ignore[no-untyped-def]
                calls["n"] += 1
                return inner.complete(messages, **kwargs)

        cache = CompletionCache(Counting())
        messages = [scripted_tool_message(("x", {}))]
        cache.complete(messages, temperature=0.7)
        cache.complete(messages, temperature=0.7)
        assert calls["n"] == 2 and cache.stats.hits == 0

    def test_search_result_cache_ttl_expiry_with_clock(self):
        class Provider:
            def __init__(self): self.calls = 0
            def search(self, query, *, k=3):
                self.calls += 1
                return [f"result-{self.calls}"]

        provider = Provider()
        now = [100.0]
        cache = SearchResultCache(provider, clock=lambda: now[0], ttl_s=50)

        assert cache.search("q") == cache.search("q")
        assert provider.calls == 1
        now[0] += 100
        cache.search("q")
        assert provider.calls == 2  # expired -> refetch

    def test_tool_results_never_cached_by_design(self):
        """Documented invariant: side-effecting tools must re-run. The eval
        harness has no tool cache at all — this test pins that fact."""
        import inspect

        from byoa.tools import ToolRegistry

        source = inspect.getsource(ToolRegistry.execute_many)
        assert "cache" not in source.lower()
