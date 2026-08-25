"""Runtime guards: budgets, repetition detection, cancellation — each
producing a distinct, observable stop reason."""

from __future__ import annotations

import threading

from byoa.agent import AgentLoop
from byoa.agent.limits import RunLimits
from byoa.llm import FakeLLM, ScriptedStream, scripted_tool_message
from byoa.tools import ToolRegistry, make_tool


def registry_with_echo() -> ToolRegistry:
    registry = ToolRegistry()
    registry.register(make_tool("echo", "", {"type": "object"}, lambda a: str(a.get("x"))))
    schema = {"type": "object", "properties": {}}
    registry.register(make_tool("fail", "", dict(schema), lambda a: 1 / 0))  # type: ignore[arg-type,return-value]
    return registry


def test_max_tool_calls_stops_run_with_distinct_reason() -> None:
    llm = FakeLLM([scripted_tool_message(("echo", {"x": i})) for i in range(5)])
    agent = AgentLoop(
        llm,
        registry_with_echo(),
        system_prompt="",
        limits=RunLimits(max_turns=10, max_tool_calls=2),
    )
    result = agent.run("loop")
    assert result.stop_reason == "max_tool_calls"
    # exactly two tool observations were appended before stopping
    assert sum(1 for m in result.messages if m.role == "tool") == 2


def test_wall_time_budget_uses_injected_clock() -> None:
    ticks = iter([0.0, 0.0, 100.0])  # start, check@turn1, check@turn2
    llm = FakeLLM([scripted_tool_message(("echo", {"x": i})) for i in range(5)])
    agent = AgentLoop(
        llm,
        registry_with_echo(),
        system_prompt="",
        limits=RunLimits(max_turns=10, wall_time_s=50.0),
        clock=lambda: next(ticks),
    )
    result = agent.run("slow task")
    assert result.stop_reason == "time_budget"
    assert result.turns == 2


def test_error_budget_stops_after_consecutive_failures() -> None:
    script = [scripted_tool_message(("fail", {})) for _ in range(6)]
    llm = FakeLLM(script)
    agent = AgentLoop(
        llm,
        registry_with_echo(),
        system_prompt="",
        limits=RunLimits(max_turns=10, max_consecutive_tool_errors=3),
    )
    result = agent.run("keep failing")
    assert result.stop_reason == "error_budget"
    errors = result.trace.tool_errors()
    assert errors == 3


def test_success_resets_consecutive_error_counter() -> None:
    registry = ToolRegistry()
    schema: dict[str, object] = {"type": "object", "properties": {}}
    registry.register(make_tool("fail", "", dict(schema), lambda a: 1 / 0))  # type: ignore[arg-type,return-value]
    registry.register(make_tool("ok", "", dict(schema), lambda a: "fine"))

    llm = FakeLLM(
        [
            scripted_tool_message(("fail", {})),
            scripted_tool_message(("ok", {})),
            scripted_tool_message(("fail", {})),
            scripted_tool_message(("fail", {})),
            scripted_tool_message(("fail", {})),
            scripted_tool_message(("fail", {})),
            "gave up after streak",
        ]
    )
    agent = AgentLoop(
        llm,
        registry,
        system_prompt="",
        limits=RunLimits(max_turns=10, max_consecutive_tool_errors=3),
    )
    result = agent.run("mixed")
    # fail(1) ok(reset) then fail x4? cap=3 trips at the third consecutive fail.
    assert result.stop_reason == "error_budget"
    tool_outputs = [m.content for m in result.messages if m.role == "tool"]
    assert "fine" in tool_outputs


def test_repetition_detector_trips_on_identical_call_result_pairs() -> None:
    same = [scripted_tool_message(("echo", {"x": "same"})) for _ in range(6)]
    llm = FakeLLM(same)
    agent = AgentLoop(
        llm,
        registry_with_echo(),
        system_prompt="",
        limits=RunLimits(max_turns=10, repeat_window=4),
    )
    result = agent.run("stuck?")
    assert result.stop_reason == "repetition_detected"


def test_repetition_not_triggered_when_results_differ() -> None:
    llm = FakeLLM([scripted_tool_message(("echo", {"x": i})) for i in range(5)] + ["done"])
    agent = AgentLoop(
        llm,
        registry_with_echo(),
        system_prompt="",
        limits=RunLimits(max_turns=10, repeat_window=4),
    )
    result = agent.run("varied")
    assert result.stop_reason == "completed"


def test_cancellation_hook_stops_between_turns() -> None:
    script = [
        scripted_tool_message(("echo", {"x": 1})),
        scripted_tool_message(("echo", {"x": 2})),
    ]
    llm = FakeLLM(script)
    state = {"checked": 0}

    def cancel_after_first_check() -> bool:
        state["checked"] += 1
        return state["checked"] > 1

    agent = AgentLoop(
        llm,
        registry_with_echo(),
        system_prompt="",
        limits=RunLimits(max_turns=5),
        should_cancel=cancel_after_first_check,
    )
    result = agent.run("cancellable")
    assert result.stop_reason == "cancelled"
    assert result.turns == 2  # first turn ran; second was blocked pre-LLM


def test_thread_based_cancellation_is_safe() -> None:
    stop = threading.Event()
    llm = FakeLLM(["answer immediately"])
    agent = AgentLoop(
        llm,
        registry_with_echo(),
        system_prompt="",
        should_cancel=stop.is_set,
    )
    result = agent.run("quick")
    assert result.stop_reason == "completed"
    stop.set()


def test_stream_script_items_flow_through_loop_unchanged() -> None:
    llm = FakeLLM([ScriptedStream(chunks=("final ", "answer"))])
    agent = AgentLoop(llm, ToolRegistry(), system_prompt="")
    result = agent.run("stream me")
    assert result.stop_reason == "completed"
    assert result.output == "final answer"
