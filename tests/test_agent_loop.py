from __future__ import annotations

from byoa.agent import AgentLoop
from byoa.context import ContextManager, estimate_tokens
from byoa.llm import FakeLLM, Message, scripted_tool_message
from byoa.tools import ToolRegistry, make_tool


def make_registry() -> ToolRegistry:
    registry = ToolRegistry()
    registry.register(
        make_tool(
            "read_idea",
            "returns a fixed idea",
            {"type": "object", "properties": {}},
            lambda args: "build a treehouse",
        )
    )
    return registry


def test_agent_completes_after_tool_roundtrip() -> None:
    llm = FakeLLM(
        [
            scripted_tool_message(("read_idea", {})),
            "The idea is: build a treehouse.",
        ]
    )
    agent = AgentLoop(llm, make_registry(), system_prompt="You use tools.")
    result = agent.run("give me an idea")

    assert result.stop_reason == "completed"
    assert "treehouse" in result.output
    assert result.turns == 2
    # turn 1: tool call + result; the model saw the observation before answering
    tool_msg = next(m for m in result.messages if m.role == "tool")
    assert "treehouse" in (tool_msg.content or "")
    assert llm.requests[1].messages[-1].role == "tool"


def test_agent_stops_at_max_turns() -> None:
    endless = [scripted_tool_message(("read_idea", {})) for _ in range(5)]
    llm = FakeLLM(endless)
    agent = AgentLoop(llm, make_registry(), system_prompt="", max_turns=3)
    result = agent.run("loop forever")

    assert result.stop_reason == "max_turns"
    assert result.turns == 3
    assert len(llm.requests) == 3


def test_unknown_tool_error_feeds_back_to_model() -> None:
    llm = FakeLLM(
        [
            scripted_tool_message(("missing_tool", {})),
            "Recovered.",
        ]
    )
    agent = AgentLoop(llm, make_registry(), system_prompt="")
    result = agent.run("use a missing tool")

    assert result.stop_reason == "completed"
    error_observation = next(m.content for m in result.messages if m.role == "tool")
    assert error_observation.startswith("ERROR: unknown tool")


def test_malformed_arguments_become_corrective_feedback() -> None:
    llm = FakeLLM(
        [
            scripted_tool_message(("calculator", {"x": "oops"})),
            "Fixed my arguments.",
        ]
    )
    registry = ToolRegistry()
    schema = {
        "type": "object",
        "properties": {"a": {"type": "number"}, "b": {"type": "number"}},
        "required": ["a", "b"],
    }
    registry.register(make_tool("calculator", "adds", schema, lambda a: str(a["a"] + a["b"])))
    agent = AgentLoop(llm, registry, system_prompt="")
    result = agent.run("add numbers")

    feedback = next(m.content for m in result.messages if m.role == "tool")
    assert feedback.startswith("ERROR: invalid arguments")
    assert "required property missing" in (feedback or "")


def test_trace_records_events() -> None:
    llm = FakeLLM([scripted_tool_message(("read_idea", {})), "done"])
    agent = AgentLoop(llm, make_registry(), system_prompt="")
    result = agent.run("trace me")

    kinds = [e.kind for e in result.trace.events]
    assert kinds == ["llm_request", "tool_call", "tool_result", "llm_request", "final"]
    rendered = result.trace.render()
    assert "tool_call read_idea" in rendered


def test_on_event_hook_fires() -> None:
    events: list[str] = []
    llm = FakeLLM(["answer"])
    agent = AgentLoop(
        llm,
        make_registry(),
        system_prompt="",
        on_event=lambda e: events.append(e.kind),
    )
    agent.run("hook test")
    assert events == ["llm_request", "final"]


def test_context_manager_view_is_compacted_not_history() -> None:
    big = "word " * 2000  # ~2500 tokens each message
    history_messages = [Message(role="user", content=big) for _ in range(4)]
    llm = FakeLLM([scripted_tool_message(("read_idea", {})), "ok"])
    cm = ContextManager(max_context_tokens=8000, keep_recent=2)
    agent = AgentLoop(llm, make_registry(), system_prompt="sys", context_manager=cm)
    agent.run("task", history=history_messages)

    sent_first_request = llm.requests[0].messages
    total = sum(estimate_tokens(m.content or "") for m in sent_first_request)
    assert total <= cm.budget()
    # The canonical history is untouched; only the view was compacted.
    full_view = [
        Message(role="system", content="sys"),
        *history_messages,
        Message(role="user", content="task"),
    ]
    uncompacted = sum(estimate_tokens(m.content or "") for m in full_view)
    assert total < uncompacted


def test_multiple_tool_calls_run_in_one_turn_with_ordered_observations() -> None:
    import threading

    registry = ToolRegistry(max_parallel_workers=2)
    barrier = threading.Barrier(2, timeout=5)

    def make(name: str, tag: str) -> None:
        def run(_args: dict[str, object]) -> str:
            barrier.wait()  # proves both ran concurrently within the turn
            return tag

        registry.register(make_tool(name, "", {"type": "object"}, run))

    make("a", "A")
    make("b", "B")

    llm = FakeLLM(
        [
            scripted_tool_message(("a", {}), ("b", {})),  # two calls, one turn
            "Both done.",
        ]
    )
    agent = AgentLoop(llm, registry, system_prompt="", max_turns=4)
    result = agent.run("do both")

    tool_msgs = [m for m in result.messages if m.role == "tool"]
    assert [m.content for m in tool_msgs] == ["A", "B"]  # order preserved
    assert result.turns == 2
