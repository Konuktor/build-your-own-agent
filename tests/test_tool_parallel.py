"""Parallel tool execution: concurrent, order-preserving, deterministic."""

from __future__ import annotations

import threading

from byoa.tools import ToolRegistry, make_tool


def build_registry() -> ToolRegistry:
    registry = ToolRegistry(max_parallel_workers=4)
    barrier = threading.Barrier(3, timeout=5)

    def slow(args: dict[str, object]) -> str:
        # All three calls must be running simultaneously to pass the barrier;
        # if execution were serial this would deadlock-timeout and fail.
        barrier.wait()
        return f"slow-{args['id']}"

    for i in range(1, 4):
        registry.register(
            make_tool(
                f"slow{i}",
                "waits for siblings",
                {"type": "object", "properties": {"id": {"type": "string"}}, "required": ["id"]},
                slow,
            )
        )
    return registry


def test_parallel_calls_overlap_and_preserve_order() -> None:
    registry = build_registry()
    calls = [(f"slow{i}", {"id": str(i)}) for i in (3, 1, 2)]  # deliberately shuffled
    results = registry.execute_many(calls)

    outputs = [r.output for r in results]
    assert outputs == ["slow-3", "slow-1", "slow-2"], "order must match input, not completion"
    assert all(r.kind == "ok" for r in results)


def test_mixed_success_and_failure_stays_ordered() -> None:
    registry = ToolRegistry()

    def ok(_args: dict[str, object]) -> str:
        return "fine"

    def boom(_args: dict[str, object]) -> str:
        raise ValueError("tool bug")

    schema: dict[str, object] = {"type": "object", "properties": {}}
    registry.register(make_tool("ok_tool", "", dict(schema), ok))
    registry.register(make_tool("boom_tool", "", dict(schema), boom))
    strict_schema = {"type": "object", "properties": {}, "additionalProperties": False}
    registry.register(make_tool("strict", "", strict_schema, ok))

    results = registry.execute_many(
        [("ok_tool", {}), ("boom_tool", {}), ("strict", {"extra": 1})], max_workers=3
    )
    kinds = [r.kind for r in results]
    assert kinds == ["ok", "host_error", "validation_error"]
    assert results[0].output == "fine"


def test_empty_batch_returns_empty() -> None:
    assert ToolRegistry().execute_many([]) == []


def test_single_call_short_circuits_thread_pool() -> None:
    registry = ToolRegistry()
    registry.register(make_tool("t", "", {"type": "object"}, lambda a: "x"))
    (result,) = registry.execute_many([("t", {})])
    assert result.output == "x"
